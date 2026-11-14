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
	mov	x1, #13
	add	x0, x0, x1
	add	x1, x29, #16
	str	x0, [x1]
	add	x0, x29, #16
.L1:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L3
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #2
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #5
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #2
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1
.L3:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #6
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-3
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #128
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L4:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L11
.L5:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L7
	mov	x1, #72
	add	x0, x0, x1
	b	.L5
.L7:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L8:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L10
	mov	x1, #-72
	add	x0, x0, x1
	b	.L8
.L10:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L4
.L11:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L12:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L16
.L13:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L15
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L13
.L15:
	mov	x1, #72
	add	x0, x0, x1
	b	.L12
.L16:
	mov	x1, #-72
	add	x0, x0, x1
.L17:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1907
.L18:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L20
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L18
.L20:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #8
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #5
	add	x1, x1, x2
	str	x1, [x0]
.L21:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L26
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L23:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L25
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L23
.L25:
	mov	x0, x2
	b	.L21
.L26:
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #272
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #136
	add	x1, x0, x1
.L27:
	ldr	x0, [x1]
	cmp	w0, #0
	beq	.L29
	mov	x0, #-72
	add	x1, x1, x0
	b	.L27
.L29:
	mov	x0, #24
	add	x0, x1, x0
.L30:
	mov	x2, #24
	add	x2, x1, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L32
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #24
	add	x3, x1, x3
	str	x2, [x3]
	b	.L30
.L32:
	mov	x17, x1
	mov	x1, x2
	mov	x2, x17
	mov	x3, #1
	add	x1, x1, x3
	mov	x3, #24
	add	x2, x2, x3
	str	x1, [x2]
.L34:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1905
	mov	x1, #48
	add	x0, x0, x1
.L36:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L40
.L37:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L39
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L37
.L39:
	mov	x1, #72
	add	x0, x0, x1
	b	.L36
.L40:
	mov	x1, #-72
	add	x0, x0, x1
.L41:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1904
.L42:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L44
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L42
.L44:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #8
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #4
	add	x1, x1, x2
	str	x1, [x0]
.L45:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L50
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L47:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L49
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L47
.L49:
	mov	x0, x2
	b	.L45
.L50:
	mov	x2, #48
	add	x3, x0, x2
	ldr	x2, [x3]
	mov	x4, #1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #7
	add	x1, x1, x2
	str	x1, [x0]
.L51:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L56
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L53:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L55
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L53
.L55:
	mov	x0, x2
	b	.L51
.L56:
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
.L57:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L59
	mov	x1, #-72
	add	x0, x0, x1
	b	.L57
.L59:
	mov	x1, #24
	add	x1, x0, x1
.L60:
	ldr	x0, [x1]
	mov	x2, #48
	add	x19, x1, x2
	cmp	w0, #0
	beq	.L1712
.L61:
	cmp	w0, #0
	bne	.L1711
.L62:
	ldr	x0, [x19]
	cmp	w0, #0
	beq	.L70
	mov	x0, #56
	add	x0, x19, x0
.L64:
	ldr	x1, [x0]
	mov	x2, #-48
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L66
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L64
.L66:
	mov	x0, x2
.L67:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L69
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L67
.L69:
	mov	x1, #64
	add	x19, x0, x1
	b	.L62
.L70:
	mov	x0, #-72
	add	x0, x19, x0
.L71:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L73
	mov	x1, #-72
	add	x0, x0, x1
	b	.L71
.L73:
	mov	x1, #72
	add	x0, x0, x1
.L74:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L82
	mov	x1, #64
	add	x0, x0, x1
.L76:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L78
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L76
.L78:
	mov	x0, x2
.L79:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L81
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L79
.L81:
	mov	x1, #64
	add	x0, x0, x1
	b	.L74
.L82:
	mov	x1, #-72
	add	x0, x0, x1
.L83:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L85
	mov	x1, #72
	sub	x0, x0, x1
	b	.L83
.L85:
	mov	x1, #56
	add	x0, x0, x1
.L86:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L88
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L86
.L88:
	mov	x0, x2
.L89:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L91
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L89
.L91:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L92:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L117
.L93:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #72
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L93
	mov	x0, x1
	mov	x1, #1
	add	x1, x2, x1
	str	x1, [x0]
.L96:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L116
.L97:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L115
.L98:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L114
.L99:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L113
.L100:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L112
.L101:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L111
.L102:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L110
.L103:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L109
.L104:
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L108
.L105:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L107
	mov	x1, #-72
	add	x0, x0, x1
	b	.L105
.L107:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L92
.L108:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L104
.L109:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L103
.L110:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L102
.L111:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L101
.L112:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L100
.L113:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L99
.L114:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L98
.L115:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L97
.L116:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L96
.L117:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L118:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L120
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L118
.L120:
	mov	x1, #-72
	add	x0, x0, x1
.L121:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L123
	mov	x1, #-72
	add	x0, x0, x1
	b	.L121
.L123:
	mov	x1, #72
	add	x0, x0, x1
.L124:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L153
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L126:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L128
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L126
.L128:
	mov	x0, x2
.L129:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L142
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L131:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L139
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L133:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L135
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L133
.L135:
	mov	x0, x2
.L136:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L138
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L136
.L138:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L131
.L139:
	mov	x1, #-64
	add	x0, x0, x1
.L140:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L129
	mov	x1, #-72
	add	x0, x0, x1
	b	.L140
.L142:
	mov	x1, #72
	add	x0, x0, x1
.L143:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L145
	mov	x1, #72
	add	x0, x0, x1
	b	.L143
.L145:
	mov	x1, #72
	sub	x0, x0, x1
.L146:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L150
.L147:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L149
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L147
.L149:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L146
.L150:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L152
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L150
.L152:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L124
.L153:
	mov	x1, #-72
	add	x0, x0, x1
.L154:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L170
.L155:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L157
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L155
.L157:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L158:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L166
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	sub	x0, x0, x1
.L160:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L162
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L160
.L162:
	mov	x0, x2
.L163:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L165
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L163
.L165:
	mov	x1, #32
	add	x0, x0, x1
	b	.L158
.L166:
	mov	x1, #-24
	add	x0, x0, x1
.L167:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L169
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L167
.L169:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L154
.L170:
	mov	x1, #72
	add	x0, x0, x1
.L171:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L173
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L171
.L173:
	mov	x1, #-72
	add	x0, x0, x1
.L174:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L176
	mov	x1, #-72
	add	x0, x0, x1
	b	.L174
.L176:
	mov	x1, #72
	add	x0, x0, x1
.L177:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L206
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L179:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L181
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L179
.L181:
	mov	x0, x2
.L182:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L195
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L184:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L192
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x0, x0, x1
.L186:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L188
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L186
.L188:
	mov	x0, x2
.L189:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L191
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L189
.L191:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L184
.L192:
	mov	x1, #-64
	add	x0, x0, x1
.L193:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L182
	mov	x1, #-72
	add	x0, x0, x1
	b	.L193
.L195:
	mov	x1, #72
	add	x0, x0, x1
.L196:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L198
	mov	x1, #72
	add	x0, x0, x1
	b	.L196
.L198:
	mov	x1, #-72
	add	x0, x0, x1
.L199:
	ldr	x1, [x0]
	mov	x2, #16
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L203
.L200:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L202
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L200
.L202:
	mov	x1, #-88
	add	x0, x0, x1
	b	.L199
.L203:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L205
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L203
.L205:
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
	b	.L177
.L206:
	mov	x1, #-72
	add	x0, x0, x1
.L207:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L223
.L208:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L210
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L208
.L210:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L211:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L219
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	sub	x0, x0, x1
.L213:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L215
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L213
.L215:
	mov	x0, x2
.L216:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L218
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L216
.L218:
	mov	x1, #32
	add	x0, x0, x1
	b	.L211
.L219:
	mov	x1, #-24
	add	x0, x0, x1
.L220:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L222
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L220
.L222:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L207
.L223:
	mov	x1, #72
	add	x0, x0, x1
.L224:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L229
	mov	x1, #32
	add	x0, x0, x1
.L226:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L228
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L226
.L228:
	mov	x1, #40
	add	x0, x0, x1
	b	.L224
.L229:
	mov	x1, #-72
	add	x0, x0, x1
.L230:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L232
	mov	x1, #-72
	add	x0, x0, x1
	b	.L230
.L232:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L233:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L240
.L234:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L236
	mov	x1, #72
	add	x0, x0, x1
	b	.L234
.L236:
	mov	x1, #-72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	sub	x0, x0, x1
.L237:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L239
	mov	x1, #-72
	add	x0, x0, x1
	b	.L237
.L239:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L233
.L240:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #168
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	add	x0, x0, x1
.L241:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L243
	mov	x1, #72
	sub	x0, x0, x1
	b	.L241
.L243:
	mov	x1, #72
	add	x0, x0, x1
.L244:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L295
	mov	x1, #24
	add	x0, x0, x1
.L246:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L248
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L246
.L248:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x0]
.L250:
	ldr	x2, [x1]
	mov	x0, #32
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L266
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L252:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L254
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L252
.L254:
	mov	x0, x2
.L255:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L265
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L257:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L264
.L258:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L260
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L258
.L260:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L261:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L263
	mov	x1, #72
	add	x0, x0, x1
	b	.L261
.L263:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L255
.L264:
	mov	x1, #72
	sub	x0, x0, x1
	b	.L257
.L265:
	mov	x1, x0
	b	.L250
.L266:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L267:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L269
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L267
.L269:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L271:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L288
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L273:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L275
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L273
.L275:
	mov	x0, x2
.L276:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L271
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L278:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L287
.L279:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L281
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L279
.L281:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L282:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L286
.L283:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L285
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L283
.L285:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L276
.L286:
	mov	x1, #72
	add	x0, x0, x1
	b	.L282
.L287:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L278
.L288:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L289:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L294
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L291:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L293
	mov	x1, #72
	add	x0, x0, x1
	b	.L291
.L293:
	mov	x1, #64
	sub	x0, x0, x1
	b	.L289
.L294:
	mov	x1, #64
	add	x0, x0, x1
	b	.L244
.L295:
	mov	x1, #-72
	add	x0, x0, x1
.L296:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L298
	mov	x1, #-72
	add	x0, x0, x1
	b	.L296
.L298:
	mov	x1, #-56
	add	x0, x0, x1
.L299:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L301
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L299
.L301:
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #19
	add	x3, x1, x3
	str	x3, [x2]
	mov	x3, #26
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	add	x0, x0, x1
.L302:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L304
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L302
.L304:
	mov	x0, x2
.L305:
	ldr	x1, [x0]
	mov	x2, #16
	add	x2, x0, x2
	cmp	w1, #0
	bne	.L1708
.L306:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L1477
	mov	x0, #-56
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #64
	sub	x0, x2, x0
.L308:
	ldr	x2, [x0]
	mov	x1, #8
	add	x1, x0, x1
	cmp	w2, #0
	beq	.L313
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x0]
	mov	x2, #-8
	add	x3, x0, x2
	ldr	x2, [x3]
	mov	x4, #1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #24
	add	x3, x0, x2
	ldr	x2, [x3]
	mov	x4, #1
	add	x2, x2, x4
	str	x2, [x3]
.L310:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L312
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L310
.L312:
	mov	x0, x1
	b	.L308
.L313:
	mov	x0, x1
.L314:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L319
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x0, x0, x1
.L316:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L318
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L316
.L318:
	mov	x1, #24
	add	x0, x0, x1
	b	.L314
.L319:
	mov	x1, #104
	add	x0, x0, x1
.L320:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L328
.L321:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L327
.L322:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L326
.L323:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L325
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L323
.L325:
	mov	x1, #72
	add	x0, x0, x1
	b	.L320
.L326:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L322
.L327:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L321
.L328:
	mov	x1, #-72
	add	x0, x0, x1
.L329:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1476
.L330:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L332
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L330
.L332:
	mov	x1, #72
	add	x0, x0, x1
.L333:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L341
	mov	x1, #40
	add	x0, x0, x1
.L335:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L337
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L335
.L337:
	mov	x0, x2
.L338:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L340
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L338
.L340:
	mov	x1, #64
	add	x0, x0, x1
	b	.L333
.L341:
	mov	x1, #-72
	add	x0, x0, x1
.L342:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L344
	mov	x1, #-72
	add	x0, x0, x1
	b	.L342
.L344:
	mov	x1, #72
	add	x0, x0, x1
.L345:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L350
	mov	x1, #16
	add	x0, x0, x1
.L347:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L349
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L347
.L349:
	mov	x1, #56
	add	x0, x0, x1
	b	.L345
.L350:
	mov	x1, #-72
	add	x0, x0, x1
.L351:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L353
	mov	x1, #-72
	add	x0, x0, x1
	b	.L351
.L353:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L354:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L379
.L355:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #72
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L355
	mov	x0, x1
	mov	x1, #1
	add	x1, x2, x1
	str	x1, [x0]
.L358:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L378
.L359:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L377
.L360:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L376
.L361:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L375
.L362:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L374
.L363:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L373
.L364:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L372
.L365:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L371
.L366:
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L370
.L367:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L369
	mov	x1, #-72
	add	x0, x0, x1
	b	.L367
.L369:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L354
.L370:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L366
.L371:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L365
.L372:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L364
.L373:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L363
.L374:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L362
.L375:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L361
.L376:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L360
.L377:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L359
.L378:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L358
.L379:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L380:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L382
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L380
.L382:
	mov	x1, #72
	sub	x0, x0, x1
.L383:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L385
	mov	x1, #-72
	add	x0, x0, x1
	b	.L383
.L385:
	mov	x1, #72
	add	x0, x0, x1
.L386:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L415
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L388:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L390
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L388
.L390:
	mov	x0, x2
.L391:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L404
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L393:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L401
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L395:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L397
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L395
.L397:
	mov	x1, #16
	sub	x0, x0, x1
.L398:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L400
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L398
.L400:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L393
.L401:
	mov	x1, #-64
	add	x0, x0, x1
.L402:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L391
	mov	x1, #-72
	add	x0, x0, x1
	b	.L402
.L404:
	mov	x1, #72
	add	x0, x0, x1
.L405:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L407
	mov	x1, #72
	add	x0, x0, x1
	b	.L405
.L407:
	mov	x1, #-72
	add	x0, x0, x1
.L408:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L412
.L409:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L411
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L409
.L411:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L408
.L412:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L414
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L412
.L414:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L386
.L415:
	mov	x1, #-72
	add	x0, x0, x1
.L416:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L432
.L417:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L419
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L417
.L419:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x0, x0, x1
.L420:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L428
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	sub	x0, x0, x1
.L422:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L424
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L422
.L424:
	mov	x0, x2
.L425:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L427
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L425
.L427:
	mov	x1, #24
	add	x0, x0, x1
	b	.L420
.L428:
	mov	x1, #-16
	add	x0, x0, x1
.L429:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L431
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L429
.L431:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L416
.L432:
	mov	x1, #72
	add	x0, x0, x1
.L433:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L441
	mov	x1, #48
	add	x0, x0, x1
.L435:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L437
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L435
.L437:
	mov	x1, #-40
	add	x0, x0, x1
.L438:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L440
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L438
.L440:
	mov	x1, #64
	add	x0, x0, x1
	b	.L433
.L441:
	mov	x1, #-72
	add	x0, x0, x1
.L442:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L444
	mov	x1, #-72
	add	x0, x0, x1
	b	.L442
.L444:
	mov	x1, #72
	add	x0, x0, x1
.L445:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L447
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L445
.L447:
	mov	x1, #-72
	add	x0, x0, x1
.L448:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L450
	mov	x1, #-72
	add	x0, x0, x1
	b	.L448
.L450:
	mov	x1, #72
	add	x0, x0, x1
.L451:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L480
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L453:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L455
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L453
.L455:
	mov	x0, x2
.L456:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L469
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L458:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L466
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L460:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L462
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L460
.L462:
	mov	x0, x2
.L463:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L465
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L463
.L465:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L458
.L466:
	mov	x1, #-64
	add	x0, x0, x1
.L467:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L456
	mov	x1, #-72
	add	x0, x0, x1
	b	.L467
.L469:
	mov	x1, #72
	add	x0, x0, x1
.L470:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L472
	mov	x1, #72
	add	x0, x0, x1
	b	.L470
.L472:
	mov	x1, #-72
	add	x0, x0, x1
.L473:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L477
.L474:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L476
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L474
.L476:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L473
.L477:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L479
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L477
.L479:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L451
.L480:
	mov	x1, #-72
	add	x0, x0, x1
.L481:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L497
.L482:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L484
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L482
.L484:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L485:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L493
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	sub	x0, x0, x1
.L487:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L489
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L487
.L489:
	mov	x0, x2
.L490:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L492
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L490
.L492:
	mov	x1, #32
	add	x0, x0, x1
	b	.L485
.L493:
	mov	x1, #-24
	add	x0, x0, x1
.L494:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L496
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L494
.L496:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L481
.L497:
	mov	x1, #72
	add	x0, x0, x1
.L498:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L503
	mov	x1, #32
	add	x0, x0, x1
.L500:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L502
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L500
.L502:
	mov	x1, #40
	add	x0, x0, x1
	b	.L498
.L503:
	mov	x1, #-72
	add	x0, x0, x1
.L504:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L506
	mov	x1, #-72
	add	x0, x0, x1
	b	.L504
.L506:
	mov	x1, #72
	add	x0, x0, x1
.L507:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L512
	mov	x1, #24
	add	x0, x0, x1
.L509:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L511
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L509
.L511:
	mov	x1, #48
	add	x0, x0, x1
	b	.L507
.L512:
	mov	x1, #-72
	add	x0, x0, x1
.L513:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L515
	mov	x1, #-72
	add	x0, x0, x1
	b	.L513
.L515:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #8
	add	x2, x1, x2
	str	x2, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L516:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L523
.L517:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L519
	mov	x1, #72
	add	x0, x0, x1
	b	.L517
.L519:
	mov	x1, #-72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	sub	x0, x0, x1
.L520:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L522
	mov	x1, #-72
	add	x0, x0, x1
	b	.L520
.L522:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L516
.L523:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L524:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L532
	mov	x1, #64
	add	x0, x0, x1
.L526:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L528
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L526
.L528:
	mov	x0, x2
.L529:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L531
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L529
.L531:
	mov	x1, #64
	add	x0, x0, x1
	b	.L524
.L532:
	mov	x1, #-72
	add	x0, x0, x1
.L533:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L535
	mov	x1, #-72
	add	x0, x0, x1
	b	.L533
.L535:
	mov	x1, #72
	add	x0, x0, x1
.L536:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L540
.L537:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L539
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L537
.L539:
	mov	x1, #72
	add	x0, x0, x1
	b	.L536
.L540:
	mov	x1, #-72
	add	x0, x0, x1
.L541:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L543
	mov	x1, #-72
	add	x0, x0, x1
	b	.L541
.L543:
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L544:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L546
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L544
.L546:
	mov	x1, #8
	add	x0, x0, x1
.L547:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L555
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x0, x0, x1
.L549:
	ldr	x1, [x0]
	mov	x2, #40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L551
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #2
	add	x1, x1, x3
	str	x1, [x2]
	b	.L549
.L551:
	mov	x0, x2
.L552:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L554
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L552
.L554:
	mov	x2, #-8
	add	x3, x0, x2
	ldr	x2, [x3]
	mov	x4, #-1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
	b	.L547
.L555:
	mov	x1, #-8
	add	x0, x0, x1
.L556:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L558
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L556
.L558:
	mov	x1, #-40
	add	x0, x0, x1
.L559:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1475
.L560:
	mov	x2, #48
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L562
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #48
	add	x3, x0, x3
	str	x2, [x3]
	b	.L560
.L562:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L563:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L565
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L563
.L565:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L567:
	ldr	x1, [x0]
	mov	x2, #32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L701
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L569:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L620
	mov	x1, #16
	add	x0, x0, x1
.L571:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L573
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L571
.L573:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x0]
.L575:
	ldr	x2, [x1]
	mov	x0, #24
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L591
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #16
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L577:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L579
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L577
.L579:
	mov	x0, x2
.L580:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L590
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L582:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L589
.L583:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L585
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L583
.L585:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L586:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L588
	mov	x1, #72
	add	x0, x0, x1
	b	.L586
.L588:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L580
.L589:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L582
.L590:
	mov	x1, x0
	b	.L575
.L591:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L592:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L594
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L592
.L594:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L596:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L613
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	add	x0, x0, x1
.L598:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L600
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L598
.L600:
	mov	x0, x2
.L601:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L596
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L603:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L612
.L604:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L606
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L604
.L606:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L607:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L611
.L608:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L610
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L608
.L610:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L601
.L611:
	mov	x1, #72
	add	x0, x0, x1
	b	.L607
.L612:
	mov	x1, #72
	sub	x0, x0, x1
	b	.L603
.L613:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L614:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L619
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L616:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L618
	mov	x1, #72
	add	x0, x0, x1
	b	.L616
.L618:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L614
.L619:
	mov	x1, #64
	add	x0, x0, x1
	b	.L569
.L620:
	mov	x1, #-72
	add	x0, x0, x1
.L621:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L623
	mov	x1, #-72
	add	x0, x0, x1
	b	.L621
.L623:
	mov	x1, #32
	add	x0, x0, x1
.L624:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L626
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L624
.L626:
	mov	x0, x2
.L627:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L662
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L629:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L637
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L631:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L633
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L631
.L633:
	mov	x0, x2
.L634:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L636
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L634
.L636:
	mov	x1, #64
	add	x0, x0, x1
	b	.L629
.L637:
	mov	x1, #64
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L638:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L641
.L639:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L627
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L639
.L641:
	mov	x1, #8
	add	x0, x0, x1
.L642:
	ldr	x2, [x0]
	mov	x1, #8
	add	x1, x0, x1
	cmp	w2, #0
	bne	.L652
.L643:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L647
.L644:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L646
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L644
.L646:
	mov	x1, #96
	sub	x0, x0, x1
	b	.L638
.L647:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L648:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L650
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L648
.L650:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L643
.L652:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x0]
	mov	x2, #40
	add	x2, x0, x2
	ldr	x0, [x2]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x2]
.L653:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L657
.L654:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L656
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L654
.L656:
	mov	x1, #-16
	add	x0, x0, x1
	b	.L642
.L657:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x3, x1, x2
	ldr	x2, [x3]
	mov	x4, #-1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #80
	sub	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L658:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L660
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L658
.L660:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L653
.L662:
	mov	x1, #24
	add	x0, x0, x1
.L663:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L665
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L663
.L665:
	mov	x0, x2
.L666:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L567
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L668:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L676
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	add	x0, x0, x1
.L670:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L672
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L670
.L672:
	mov	x0, x2
.L673:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L675
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L673
.L675:
	mov	x1, #64
	add	x0, x0, x1
	b	.L668
.L676:
	mov	x1, #64
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L677:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L700
	mov	x1, #8
	add	x1, x0, x1
.L679:
	ldr	x2, [x1]
	mov	x0, #16
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L689
.L680:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L685
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L682:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L684
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L682
.L684:
	mov	x1, #8
	add	x0, x0, x1
	b	.L680
.L685:
	mov	x1, #-8
	add	x0, x0, x1
.L686:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L688
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L686
.L688:
	mov	x1, #-88
	add	x0, x0, x1
	b	.L677
.L689:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #40
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L690:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L695
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L692:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L694
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L692
.L694:
	mov	x1, #8
	add	x0, x0, x1
	b	.L690
.L695:
	mov	x1, #-8
	add	x0, x0, x1
.L696:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L698
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L696
.L698:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L679
.L700:
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L666
.L701:
	mov	x0, x2
.L702:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	bne	.L1474
.L703:
	ldr	x1, [x2]
	mov	x0, #72
	add	x0, x2, x0
	cmp	w1, #0
	beq	.L731
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x1, x2, x1
	ldr	x1, [x1]
	mov	x3, #1
	add	x1, x1, x3
	mov	x3, #32
	add	x2, x2, x3
	str	x1, [x2]
.L705:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L707
	mov	x1, #72
	add	x0, x0, x1
	b	.L705
.L707:
	mov	x1, #-72
	add	x0, x0, x1
.L708:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L730
	mov	x1, #8
	add	x0, x0, x1
.L710:
	ldr	x2, [x0]
	mov	x1, #8
	add	x1, x0, x1
	cmp	w2, #0
	bne	.L720
.L711:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L715
.L712:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L714
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L712
.L714:
	mov	x1, #96
	sub	x0, x0, x1
	b	.L708
.L715:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L716:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L718
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L716
.L718:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L711
.L720:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x0]
	mov	x2, #40
	add	x2, x0, x2
	ldr	x0, [x2]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x2]
.L721:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L725
.L722:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L724
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L722
.L724:
	mov	x1, #-16
	add	x0, x0, x1
	b	.L710
.L725:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x3, x1, x2
	ldr	x2, [x3]
	mov	x4, #-1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #80
	sub	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L726:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L728
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L726
.L728:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L721
.L730:
	mov	x2, x0
	b	.L703
.L731:
	mov	x1, x0
	mov	x0, x2
.L732:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	bne	.L1473
.L733:
	mov	x2, #24
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	bne	.L1472
.L734:
	mov	x2, #32
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L736
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #32
	add	x3, x0, x3
	str	x2, [x3]
	b	.L734
.L736:
	mov	x0, x1
.L737:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L743
.L738:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L742
.L739:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L741
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L739
.L741:
	mov	x1, #72
	add	x0, x0, x1
	b	.L737
.L742:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L738
.L743:
	mov	x1, #-72
	add	x0, x0, x1
.L744:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L746
	mov	x1, #-72
	add	x0, x0, x1
	b	.L744
.L746:
	mov	x1, #72
	add	x0, x0, x1
.L747:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L755
	mov	x1, #40
	add	x0, x0, x1
.L749:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L751
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L749
.L751:
	mov	x1, #-32
	add	x0, x0, x1
.L752:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L754
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L752
.L754:
	mov	x1, #64
	add	x0, x0, x1
	b	.L747
.L755:
	mov	x1, #-72
	add	x0, x0, x1
.L756:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L758
	mov	x1, #-72
	add	x0, x0, x1
	b	.L756
.L758:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L759:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L784
.L760:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #72
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L760
	mov	x0, x1
	mov	x1, #1
	add	x1, x2, x1
	str	x1, [x0]
.L763:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L783
.L764:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L782
.L765:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L781
.L766:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L780
.L767:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L779
.L768:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L778
.L769:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L777
.L770:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L776
.L771:
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L775
.L772:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L774
	mov	x1, #-72
	add	x0, x0, x1
	b	.L772
.L774:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L759
.L775:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L771
.L776:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L770
.L777:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L769
.L778:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L768
.L779:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L767
.L780:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L766
.L781:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L765
.L782:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L764
.L783:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L763
.L784:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L785:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L787
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L785
.L787:
	mov	x1, #-72
	add	x0, x0, x1
.L788:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L790
	mov	x1, #-72
	add	x0, x0, x1
	b	.L788
.L790:
	mov	x1, #72
	add	x0, x0, x1
.L791:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L820
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L793:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L795
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L793
.L795:
	mov	x0, x2
.L796:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L809
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L798:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L806
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L800:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L802
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L800
.L802:
	mov	x0, x2
.L803:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L805
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L803
.L805:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L798
.L806:
	mov	x1, #-64
	add	x0, x0, x1
.L807:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L796
	mov	x1, #-72
	add	x0, x0, x1
	b	.L807
.L809:
	mov	x1, #72
	add	x0, x0, x1
.L810:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L812
	mov	x1, #72
	add	x0, x0, x1
	b	.L810
.L812:
	mov	x1, #72
	sub	x0, x0, x1
.L813:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L817
.L814:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L816
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L814
.L816:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L813
.L817:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L819
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L817
.L819:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L791
.L820:
	mov	x1, #-72
	add	x0, x0, x1
.L821:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L837
.L822:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L824
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L822
.L824:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x0, x0, x1
.L825:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L833
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	sub	x0, x0, x1
.L827:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L829
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L827
.L829:
	mov	x0, x2
.L830:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L832
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L830
.L832:
	mov	x1, #24
	add	x0, x0, x1
	b	.L825
.L833:
	mov	x1, #-16
	add	x0, x0, x1
.L834:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L836
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L834
.L836:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L821
.L837:
	mov	x1, #72
	add	x0, x0, x1
.L838:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L843
	mov	x1, #24
	add	x0, x0, x1
.L840:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L842
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L840
.L842:
	mov	x1, #48
	add	x0, x0, x1
	b	.L838
.L843:
	mov	x1, #-72
	add	x0, x0, x1
.L844:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1471
.L845:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L847
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L845
.L847:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L848:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L855
.L849:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L851
	mov	x1, #72
	add	x0, x0, x1
	b	.L849
.L851:
	mov	x1, #-72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	sub	x0, x0, x1
.L852:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L854
	mov	x1, #-72
	add	x0, x0, x1
	b	.L852
.L854:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L848
.L855:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L856:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L907
	mov	x1, #24
	add	x0, x0, x1
.L858:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L860
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L858
.L860:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x0]
.L862:
	ldr	x2, [x1]
	mov	x0, #32
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L878
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L864:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L866
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L864
.L866:
	mov	x0, x2
.L867:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L877
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L869:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L876
.L870:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L872
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L870
.L872:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L873:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L875
	mov	x1, #72
	add	x0, x0, x1
	b	.L873
.L875:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L867
.L876:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L869
.L877:
	mov	x1, x0
	b	.L862
.L878:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L879:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L881
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L879
.L881:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L883:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L900
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L885:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L887
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L885
.L887:
	mov	x0, x2
.L888:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L883
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L890:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L899
.L891:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L893
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L891
.L893:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L894:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L898
.L895:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L897
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L895
.L897:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L888
.L898:
	mov	x1, #72
	add	x0, x0, x1
	b	.L894
.L899:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L890
.L900:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L901:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L906
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L903:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L905
	mov	x1, #72
	add	x0, x0, x1
	b	.L903
.L905:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L901
.L906:
	mov	x1, #64
	add	x0, x0, x1
	b	.L856
.L907:
	mov	x1, #-72
	add	x0, x0, x1
.L908:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L910
	mov	x1, #-72
	add	x0, x0, x1
	b	.L908
.L910:
	mov	x1, #24
	add	x0, x0, x1
.L911:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L913
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L911
.L913:
	mov	x0, x2
.L914:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L947
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L916:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L924
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x0, x0, x1
.L918:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L920
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L918
.L920:
	mov	x0, x2
.L921:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L923
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L921
.L923:
	mov	x1, #64
	add	x0, x0, x1
	b	.L916
.L924:
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L925:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L914
	mov	x1, #8
	add	x0, x0, x1
.L927:
	ldr	x2, [x0]
	mov	x1, #16
	add	x1, x0, x1
	cmp	w2, #0
	bne	.L937
.L928:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L932
.L929:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L931
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L929
.L931:
	mov	x1, #-104
	add	x0, x0, x1
	b	.L925
.L932:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #-8
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L933:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L935
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #96
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L933
.L935:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L928
.L937:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x0]
	mov	x2, #8
	add	x2, x0, x2
	ldr	x0, [x2]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x2]
.L938:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L942
.L939:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L941
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #96
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L939
.L941:
	mov	x1, #-24
	add	x0, x0, x1
	b	.L927
.L942:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #-8
	add	x3, x1, x2
	ldr	x2, [x3]
	mov	x4, #-1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #88
	sub	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L943:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L945
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L943
.L945:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L938
.L947:
	mov	x1, #32
	add	x0, x0, x1
.L948:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L950
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L948
.L950:
	mov	x1, x2
.L951:
	ldr	x2, [x1]
	mov	x0, #72
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1436
.L952:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L960
.L953:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L959
.L954:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L958
.L955:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L957
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L955
.L957:
	mov	x1, #72
	add	x0, x0, x1
	b	.L952
.L958:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L954
.L959:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L953
.L960:
	mov	x1, #-72
	add	x0, x0, x1
.L961:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1435
.L962:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1434
.L963:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L965
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L963
.L965:
	mov	x1, #72
	add	x0, x0, x1
.L966:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L974
	mov	x1, #56
	add	x0, x0, x1
.L968:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L970
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L968
.L970:
	mov	x1, #-48
	add	x0, x0, x1
.L971:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L973
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L971
.L973:
	mov	x1, #64
	add	x0, x0, x1
	b	.L966
.L974:
	mov	x1, #-72
	add	x0, x0, x1
.L975:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L977
	mov	x1, #-72
	add	x0, x0, x1
	b	.L975
.L977:
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L978:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L980
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L978
.L980:
	mov	x1, #16
	add	x0, x0, x1
.L981:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L989
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x0, x0, x1
.L983:
	ldr	x1, [x0]
	mov	x2, #40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L985
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #2
	add	x1, x1, x3
	str	x1, [x2]
	b	.L983
.L985:
	mov	x0, x2
.L986:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L988
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L986
.L988:
	mov	x2, #-8
	add	x3, x0, x2
	ldr	x2, [x3]
	mov	x4, #-1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
	b	.L981
.L989:
	mov	x1, #-16
	add	x0, x0, x1
.L990:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L992
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L990
.L992:
	mov	x1, #-40
	add	x0, x0, x1
.L993:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L995
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L993
.L995:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L996:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L998
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L996
.L998:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1000:
	ldr	x1, [x0]
	mov	x2, #32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1141
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1002:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1053
	mov	x1, #24
	add	x0, x0, x1
.L1004:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1006
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1004
.L1006:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x0]
.L1008:
	ldr	x2, [x1]
	mov	x0, #16
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1024
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L1010:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1012
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1010
.L1012:
	mov	x0, x2
.L1013:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1023
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #-72
	add	x0, x0, x1
.L1015:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1022
.L1016:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1018
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1016
.L1018:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1019:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1021
	mov	x1, #72
	add	x0, x0, x1
	b	.L1019
.L1021:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1013
.L1022:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1015
.L1023:
	mov	x1, x0
	b	.L1008
.L1024:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1025:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1027
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1025
.L1027:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1029:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1046
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L1031:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1033
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1031
.L1033:
	mov	x1, #24
	sub	x0, x0, x1
.L1034:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1029
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1036:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1045
.L1037:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1039
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1037
.L1039:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1040:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1044
.L1041:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1043
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1041
.L1043:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1034
.L1044:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1040
.L1045:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1036
.L1046:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L1047:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1052
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L1049:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1051
	mov	x1, #72
	add	x0, x0, x1
	b	.L1049
.L1051:
	mov	x1, #64
	sub	x0, x0, x1
	b	.L1047
.L1052:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1002
.L1053:
	mov	x1, #-72
	add	x0, x0, x1
.L1054:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1056
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1054
.L1056:
	mov	x1, #24
	add	x0, x0, x1
.L1057:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1059
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1057
.L1059:
	mov	x0, x2
.L1060:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1102
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1062:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1070
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	add	x0, x0, x1
.L1064:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1066
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1064
.L1066:
	mov	x0, x2
.L1067:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1069
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1067
.L1069:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1062
.L1070:
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1071:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1080
.L1072:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1074
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1072
.L1074:
	mov	x1, #56
	add	x0, x0, x1
.L1075:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1077
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1075
.L1077:
	mov	x0, x2
.L1078:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1060
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1078
.L1080:
	mov	x1, #8
	add	x1, x0, x1
.L1081:
	ldr	x2, [x1]
	mov	x0, #16
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1091
.L1082:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1087
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1084:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1086
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1084
.L1086:
	mov	x1, #8
	add	x0, x0, x1
	b	.L1082
.L1087:
	mov	x1, #-8
	add	x0, x0, x1
.L1088:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1090
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1088
.L1090:
	mov	x1, #-88
	add	x0, x0, x1
	b	.L1071
.L1091:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1092:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1097
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1094:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1096
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1094
.L1096:
	mov	x1, #8
	add	x0, x0, x1
	b	.L1092
.L1097:
	mov	x1, #-8
	add	x0, x0, x1
.L1098:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1100
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1098
.L1100:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L1081
.L1102:
	mov	x1, #32
	add	x0, x0, x1
.L1103:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1105
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1103
.L1105:
	mov	x0, x2
.L1106:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1109
.L1107:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1000
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1107
.L1109:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1110:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1118
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L1112:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1114
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1112
.L1114:
	mov	x0, x2
.L1115:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1117
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1115
.L1117:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1110
.L1118:
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1119:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1106
	mov	x1, #8
	add	x0, x0, x1
.L1121:
	ldr	x2, [x0]
	mov	x1, #8
	add	x1, x0, x1
	cmp	w2, #0
	bne	.L1131
.L1122:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1126
.L1123:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1125
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1123
.L1125:
	mov	x1, #-96
	add	x0, x0, x1
	b	.L1119
.L1126:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1127:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1129
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1127
.L1129:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L1122
.L1131:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x0]
	mov	x2, #32
	add	x2, x0, x2
	ldr	x0, [x2]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x2]
.L1132:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1136
.L1133:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1135
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1133
.L1135:
	mov	x1, #-16
	add	x0, x0, x1
	b	.L1121
.L1136:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x3, x1, x2
	ldr	x2, [x3]
	mov	x4, #-1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #80
	sub	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1137:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1139
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1137
.L1139:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L1132
.L1141:
	mov	x0, x2
.L1142:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1144
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1142
.L1144:
	mov	x0, x2
.L1145:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1181
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1147:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1149
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1147
.L1149:
	mov	x1, #56
	add	x0, x0, x1
.L1150:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1152
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1150
.L1152:
	mov	x0, x2
.L1153:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1155
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1153
.L1155:
	mov	x1, #72
	add	x0, x0, x1
.L1156:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1158
	mov	x1, #72
	add	x0, x0, x1
	b	.L1156
.L1158:
	mov	x1, #-72
	add	x0, x0, x1
.L1159:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1145
	mov	x1, #8
	add	x0, x0, x1
.L1161:
	ldr	x2, [x0]
	mov	x1, #8
	add	x1, x0, x1
	cmp	w2, #0
	bne	.L1171
.L1162:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1166
.L1163:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1165
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1163
.L1165:
	mov	x1, #96
	sub	x0, x0, x1
	b	.L1159
.L1166:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1167:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1169
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1167
.L1169:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L1162
.L1171:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x0]
	mov	x2, #32
	add	x2, x0, x2
	ldr	x0, [x2]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x2]
.L1172:
	ldr	x2, [x1]
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1176
.L1173:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1175
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1173
.L1175:
	mov	x1, #-16
	add	x0, x0, x1
	b	.L1161
.L1176:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x3, x1, x2
	ldr	x2, [x3]
	mov	x4, #-1
	add	x2, x2, x4
	str	x2, [x3]
	mov	x2, #80
	sub	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1177:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1179
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1177
.L1179:
	mov	x1, #-8
	add	x0, x0, x1
	mov	x1, x0
	b	.L1172
.L1181:
	mov	x1, #72
	add	x0, x0, x1
.L1182:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1188
.L1183:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1187
.L1184:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1186
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1184
.L1186:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1182
.L1187:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1183
.L1188:
	mov	x1, #-72
	add	x0, x0, x1
.L1189:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1433
.L1190:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1432
.L1191:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1193
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1191
.L1193:
	mov	x1, #72
	add	x0, x0, x1
.L1194:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1202
	mov	x1, #40
	add	x0, x0, x1
.L1196:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1198
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1196
.L1198:
	mov	x0, x2
.L1199:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1201
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1199
.L1201:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1194
.L1202:
	mov	x1, #-72
	add	x0, x0, x1
.L1203:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1205
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1203
.L1205:
	mov	x1, #72
	add	x0, x0, x1
.L1206:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1214
	mov	x1, #48
	add	x0, x0, x1
.L1208:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1210
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1208
.L1210:
	mov	x0, x2
.L1211:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1213
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1211
.L1213:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1206
.L1214:
	mov	x1, #-72
	add	x0, x0, x1
.L1215:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1217
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1215
.L1217:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L1218:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1243
.L1219:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #72
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1219
	mov	x0, x1
	mov	x1, #1
	add	x1, x2, x1
	str	x1, [x0]
.L1222:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1242
.L1223:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1241
.L1224:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1240
.L1225:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1239
.L1226:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1238
.L1227:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1237
.L1228:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1236
.L1229:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1235
.L1230:
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1234
.L1231:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1233
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1231
.L1233:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L1218
.L1234:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1230
.L1235:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1229
.L1236:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1228
.L1237:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1227
.L1238:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1226
.L1239:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1225
.L1240:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1224
.L1241:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1223
.L1242:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1222
.L1243:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L1244:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1246
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L1244
.L1246:
	mov	x1, #-72
	add	x0, x0, x1
.L1247:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1249
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1247
.L1249:
	mov	x1, #72
	add	x0, x0, x1
.L1250:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1279
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L1252:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1254
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1252
.L1254:
	mov	x0, x2
.L1255:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1268
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1257:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1265
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L1259:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1261
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1259
.L1261:
	mov	x0, x2
.L1262:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1264
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1262
.L1264:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L1257
.L1265:
	mov	x1, #-64
	add	x0, x0, x1
.L1266:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1255
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1266
.L1268:
	mov	x1, #72
	add	x0, x0, x1
.L1269:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1271
	mov	x1, #72
	add	x0, x0, x1
	b	.L1269
.L1271:
	mov	x1, #-72
	add	x0, x0, x1
.L1272:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L1276
.L1273:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1275
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1273
.L1275:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L1272
.L1276:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1278
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1276
.L1278:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L1250
.L1279:
	mov	x1, #-72
	add	x0, x0, x1
.L1280:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1296
.L1281:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L1283
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L1281
.L1283:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L1284:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1292
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	sub	x0, x0, x1
.L1286:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1288
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1286
.L1288:
	mov	x0, x2
.L1289:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1291
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1289
.L1291:
	mov	x1, #32
	add	x0, x0, x1
	b	.L1284
.L1292:
	mov	x1, #-24
	add	x0, x0, x1
.L1293:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1295
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1293
.L1295:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1280
.L1296:
	mov	x1, #72
	add	x0, x0, x1
.L1297:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1299
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L1297
.L1299:
	mov	x1, #-72
	add	x0, x0, x1
.L1300:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1302
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1300
.L1302:
	mov	x1, #72
	add	x0, x0, x1
.L1303:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1332
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L1305:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1307
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1305
.L1307:
	mov	x0, x2
.L1308:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1321
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1310:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1318
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x0, x0, x1
.L1312:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1314
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1312
.L1314:
	mov	x0, x2
.L1315:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1317
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1315
.L1317:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L1310
.L1318:
	mov	x1, #-64
	add	x0, x0, x1
.L1319:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1308
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1319
.L1321:
	mov	x1, #72
	add	x0, x0, x1
.L1322:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1324
	mov	x1, #72
	add	x0, x0, x1
	b	.L1322
.L1324:
	mov	x1, #-72
	add	x0, x0, x1
.L1325:
	ldr	x1, [x0]
	mov	x2, #16
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L1329
.L1326:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1328
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1326
.L1328:
	mov	x1, #-88
	add	x0, x0, x1
	b	.L1325
.L1329:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1331
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1329
.L1331:
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
	b	.L1303
.L1332:
	mov	x1, #-72
	add	x0, x0, x1
.L1333:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1349
.L1334:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L1336
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L1334
.L1336:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L1337:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1345
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	sub	x0, x0, x1
.L1339:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1341
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1339
.L1341:
	mov	x0, x2
.L1342:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1344
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1342
.L1344:
	mov	x1, #32
	add	x0, x0, x1
	b	.L1337
.L1345:
	mov	x1, #-24
	add	x0, x0, x1
.L1346:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1348
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1346
.L1348:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1333
.L1349:
	mov	x1, #72
	add	x0, x0, x1
.L1350:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1355
	mov	x1, #32
	add	x0, x0, x1
.L1352:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1354
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1352
.L1354:
	mov	x1, #40
	add	x0, x0, x1
	b	.L1350
.L1355:
	mov	x1, #-72
	add	x0, x0, x1
.L1356:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1358
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1356
.L1358:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L1359:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1366
.L1360:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1362
	mov	x1, #72
	add	x0, x0, x1
	b	.L1360
.L1362:
	mov	x1, #-72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	sub	x0, x0, x1
.L1363:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1365
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1363
.L1365:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L1359
.L1366:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #168
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	add	x0, x0, x1
.L1367:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1369
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1367
.L1369:
	mov	x1, #72
	add	x0, x0, x1
.L1370:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1421
	mov	x1, #24
	add	x0, x0, x1
.L1372:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1374
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1372
.L1374:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x0]
.L1376:
	ldr	x2, [x1]
	mov	x0, #32
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1392
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L1378:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1380
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1378
.L1380:
	mov	x0, x2
.L1381:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1391
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1383:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1390
.L1384:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1386
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1384
.L1386:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1387:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1389
	mov	x1, #72
	add	x0, x0, x1
	b	.L1387
.L1389:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1381
.L1390:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1383
.L1391:
	mov	x1, x0
	b	.L1376
.L1392:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1393:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1395
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1393
.L1395:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1397:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1414
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L1399:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1401
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1399
.L1401:
	mov	x0, x2
.L1402:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1397
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1404:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1413
.L1405:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1407
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1405
.L1407:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1408:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1412
.L1409:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1411
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1409
.L1411:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1402
.L1412:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1408
.L1413:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1404
.L1414:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L1415:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1420
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L1417:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1419
	mov	x1, #72
	add	x0, x0, x1
	b	.L1417
.L1419:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L1415
.L1420:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1370
.L1421:
	mov	x1, #-72
	add	x0, x0, x1
.L1422:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1424
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1422
.L1424:
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x0, x0, x1
.L1425:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1427
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1425
.L1427:
	mov	x0, x2
.L1428:
	ldr	x1, [x0]
	mov	x2, #16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L306
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1430:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1428
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1430
.L1432:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1190
.L1433:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1189
.L1434:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L962
.L1435:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L961
.L1436:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1437:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1445
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L1439:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1441
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1439
.L1441:
	mov	x0, x2
.L1442:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1444
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1442
.L1444:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1437
.L1445:
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1446:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1469
	mov	x1, #8
	add	x1, x0, x1
.L1448:
	ldr	x2, [x1]
	mov	x0, #24
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1458
.L1449:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1454
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1451:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1453
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1451
.L1453:
	mov	x1, #8
	add	x0, x0, x1
	b	.L1449
.L1454:
	mov	x1, #-8
	add	x0, x0, x1
.L1455:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1457
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1455
.L1457:
	mov	x1, #-96
	add	x0, x0, x1
	b	.L1446
.L1458:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #8
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1459:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1464
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #96
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1461:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1463
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1461
.L1463:
	mov	x1, #8
	add	x0, x0, x1
	b	.L1459
.L1464:
	mov	x1, #-8
	add	x0, x0, x1
.L1465:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1467
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1465
.L1467:
	mov	x1, #-16
	add	x0, x0, x1
	mov	x1, x0
	b	.L1448
.L1469:
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, x0
	b	.L951
.L1471:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L844
.L1472:
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #24
	add	x3, x0, x3
	str	x2, [x3]
	b	.L733
.L1473:
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L732
.L1474:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L702
.L1475:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L559
.L1476:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L329
.L1477:
	mov	x0, #-16
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #16
	add	x0, x2, x0
.L1478:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x19, x0, x2
	cmp	w1, #0
	beq	.L1480
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1478
.L1480:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L1481:
	ldr	x0, [x19]
	mov	x1, #32
	add	x20, x19, x1
	cmp	w0, #0
	beq	.L1483
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x19]
	mov	x0, #32
	add	x0, x19, x0
	ldr	x0, [x0]
	mov	x1, #-1
	add	x0, x0, x1
	mov	x1, #32
	add	x1, x19, x1
	str	x0, [x1]
	mov	x0, #16
	sub	x0, x19, x0
	ldr	x0, [x0]
	bl	putchar
	b	.L1481
.L1483:
	mov	x19, x20
.L1484:
	ldr	x0, [x19]
	cmp	w0, #0
	bne	.L1707
.L1485:
	mov	x1, #-24
	add	x1, x19, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1706
.L1486:
	mov	x1, #16
	sub	x1, x19, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1705
.L1487:
	mov	x1, #8
	sub	x1, x19, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1704
.L1488:
	cmp	w0, #0
	bne	.L1703
.L1489:
	mov	x0, #8
	add	x0, x19, x0
	ldr	x0, [x0]
	cmp	w0, #0
	bne	.L1702
.L1490:
	mov	x0, #16
	add	x0, x19, x0
	ldr	x0, [x0]
	cmp	w0, #0
	beq	.L1492
	mov	x1, #-1
	add	x0, x0, x1
	mov	x1, #16
	add	x1, x19, x1
	str	x0, [x1]
	b	.L1490
.L1492:
	mov	x0, #40
	add	x0, x19, x0
.L1493:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1507
.L1494:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1506
.L1495:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1505
.L1496:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1504
.L1497:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1503
.L1498:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1502
.L1499:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1501
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1499
.L1501:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1493
.L1502:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1498
.L1503:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1497
.L1504:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1496
.L1505:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1495
.L1506:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1494
.L1507:
	mov	x1, #-72
	add	x0, x0, x1
.L1508:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1510
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1508
.L1510:
	mov	x1, #72
	add	x0, x0, x1
.L1511:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1515
.L1512:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1514
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1512
.L1514:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1511
.L1515:
	mov	x1, #-72
	add	x0, x0, x1
.L1516:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1518
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1516
.L1518:
	mov	x1, #8
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #11
	add	x1, x1, x2
	str	x1, [x0]
.L1519:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1524
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L1521:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1523
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1521
.L1523:
	mov	x0, x2
	b	.L1519
.L1524:
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #104
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1525:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1527
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1525
.L1527:
	mov	x1, #56
	add	x0, x0, x1
.L1528:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1530
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1528
.L1530:
	mov	x0, x2
.L1531:
	ldr	x1, [x0]
	mov	x2, #56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1552
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
.L1533:
	cmp	w1, #0
	beq	.L1535
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1533
.L1535:
	mov	x1, #72
	add	x0, x0, x1
.L1536:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1538
	mov	x1, #72
	add	x0, x0, x1
	b	.L1536
.L1538:
	mov	x1, #72
	sub	x0, x0, x1
.L1539:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1531
	mov	x1, #56
	add	x0, x0, x1
.L1541:
	ldr	x1, [x0]
	mov	x2, #-48
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1543
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1541
.L1543:
	mov	x0, x2
.L1544:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1551
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1546:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1550
.L1547:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1549
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1547
.L1549:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #80
	add	x0, x0, x1
	b	.L1544
.L1550:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1546
.L1551:
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1539
.L1552:
	mov	x0, x2
.L1553:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1555
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1553
.L1555:
	mov	x1, x2
.L1556:
	ldr	x0, [x1]
	mov	x2, #56
	add	x2, x1, x2
	cmp	w0, #0
	beq	.L1596
	mov	x2, #-1
	add	x0, x0, x2
	str	x0, [x1]
	mov	x0, #56
	add	x0, x1, x0
	ldr	x0, [x0]
	mov	x2, #1
	add	x0, x0, x2
	mov	x2, #56
	add	x2, x1, x2
	str	x0, [x2]
	mov	x0, #72
	add	x0, x1, x0
.L1558:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1566
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L1560:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1562
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-32
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1560
.L1562:
	mov	x0, x2
.L1563:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1565
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1563
.L1565:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1558
.L1566:
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1567:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1572
	mov	x1, #40
	add	x0, x0, x1
.L1569:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1571
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1569
.L1571:
	mov	x1, #-112
	add	x0, x0, x1
	b	.L1567
.L1572:
	mov	x1, #72
	add	x0, x0, x1
.L1573:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1575
	mov	x1, #72
	add	x0, x0, x1
	b	.L1573
.L1575:
	mov	x1, #72
	sub	x1, x0, x1
.L1576:
	ldr	x2, [x1]
	mov	x0, #56
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1592
.L1577:
	mov	x3, #8
	add	x3, x1, x3
	ldr	x3, [x3]
	cmp	w3, #0
	beq	.L1579
	mov	x4, #-1
	add	x3, x3, x4
	mov	x4, #8
	add	x4, x1, x4
	str	x3, [x4]
	b	.L1577
.L1579:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
.L1580:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1588
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	sub	x0, x0, x1
.L1582:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1584
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1582
.L1584:
	mov	x0, x2
.L1585:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1587
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1585
.L1587:
	mov	x1, #56
	add	x0, x0, x1
	b	.L1580
.L1588:
	mov	x1, #-48
	add	x0, x0, x1
.L1589:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1591
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1589
.L1591:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x1, x0, x1
	b	.L1576
.L1592:
	mov	x0, #56
	add	x0, x1, x0
	ldr	x0, [x0]
	mov	x2, #-1
	add	x0, x0, x2
	mov	x2, #56
	add	x2, x1, x2
	str	x0, [x2]
.L1593:
	mov	x0, #24
	add	x0, x1, x0
	ldr	x0, [x0]
	cmp	w0, #0
	beq	.L1595
	mov	x2, #-1
	add	x0, x0, x2
	mov	x2, #24
	add	x2, x1, x2
	str	x0, [x2]
	b	.L1593
.L1595:
	mov	x2, #1
	add	x0, x0, x2
	mov	x2, #24
	add	x2, x1, x2
	str	x0, [x2]
	b	.L1556
.L1596:
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1598:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1600
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1598
.L1600:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1602:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1701
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1604:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1609
	mov	x1, #40
	add	x0, x0, x1
.L1606:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1608
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1606
.L1608:
	mov	x1, #32
	add	x0, x0, x1
	b	.L1604
.L1609:
	mov	x1, #-72
	add	x0, x0, x1
.L1610:
	ldr	x1, [x0]
	mov	x2, #8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1626
.L1611:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L1613
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L1611
.L1613:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x1, x0, x1
.L1614:
	ldr	x2, [x1]
	mov	x0, #48
	sub	x0, x1, x0
	cmp	w2, #0
	bne	.L1618
.L1615:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1617
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1615
.L1617:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1610
.L1618:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #-56
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1619:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1621
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1619
.L1621:
	mov	x0, x2
.L1622:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1624
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1622
.L1624:
	mov	x1, #56
	add	x0, x0, x1
	mov	x1, x0
	b	.L1614
.L1626:
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x1, #8
	add	x1, x2, x1
	ldr	x1, [x1]
	mov	x3, #5
	add	x1, x1, x3
	mov	x3, #8
	add	x2, x2, x3
	str	x1, [x2]
.L1628:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1633
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L1630:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1632
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1630
.L1632:
	mov	x0, x2
	b	.L1628
.L1633:
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1634:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1636
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1634
.L1636:
	mov	x1, #72
	add	x0, x0, x1
.L1637:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1687
	mov	x1, #40
	add	x0, x0, x1
.L1639:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1641
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1639
.L1641:
	mov	x17, x2
	mov	x2, x1
	mov	x1, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x0]
.L1643:
	ldr	x2, [x1]
	mov	x0, #56
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1659
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #40
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L1645:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1647
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1645
.L1647:
	mov	x1, #56
	sub	x0, x0, x1
.L1648:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1658
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1650:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1657
.L1651:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1653
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1651
.L1653:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1654:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1656
	mov	x1, #72
	add	x0, x0, x1
	b	.L1654
.L1656:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1648
.L1657:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1650
.L1658:
	mov	x1, x0
	b	.L1643
.L1659:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1660:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1662
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1660
.L1662:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x0, x0, x1
.L1663:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1680
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L1665:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1667
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1665
.L1667:
	mov	x0, x2
.L1668:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1663
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1670:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1679
.L1671:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1673
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1671
.L1673:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1674:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1678
.L1675:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1677
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1675
.L1677:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1668
.L1678:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1674
.L1679:
	mov	x1, #72
	sub	x0, x0, x1
	b	.L1670
.L1680:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L1681:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1686
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L1683:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1685
	mov	x1, #72
	add	x0, x0, x1
	b	.L1683
.L1685:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L1681
.L1686:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1637
.L1687:
	mov	x1, #72
	sub	x0, x0, x1
.L1688:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1700
.L1689:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1691
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1689
.L1691:
	mov	x1, #8
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #5
	add	x1, x1, x2
	str	x1, [x0]
.L1692:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1697
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L1694:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1696
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1694
.L1696:
	mov	x0, x2
	b	.L1692
.L1697:
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1698:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1602
	mov	x1, #72
	sub	x0, x0, x1
	b	.L1698
.L1700:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1688
.L1701:
	mov	x1, #24
	add	x1, x0, x1
	b	.L60
.L1702:
	mov	x1, #-1
	add	x0, x0, x1
	mov	x1, #8
	add	x1, x19, x1
	str	x0, [x1]
	b	.L1489
.L1703:
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x19]
	b	.L1488
.L1704:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	sub	x2, x19, x2
	str	x1, [x2]
	b	.L1487
.L1705:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	sub	x2, x19, x2
	str	x1, [x2]
	b	.L1486
.L1706:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x19, x2
	str	x1, [x2]
	b	.L1485
.L1707:
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x19]
	mov	x0, #-56
	add	x0, x19, x0
	ldr	x0, [x0]
	bl	putchar
	b	.L1484
.L1708:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1709:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L305
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1709
.L1711:
	mov	x2, #-1
	add	x0, x0, x2
	str	x0, [x1]
	b	.L61
.L1712:
	mov	x0, #-32
	add	x0, x1, x0
	ldr	x0, [x0]
	bl	putchar
.L1713:
	ldr	x0, [x19]
	cmp	w0, #0
	beq	.L1717
.L1714:
	mov	x0, #48
	add	x0, x19, x0
	ldr	x0, [x0]
	cmp	w0, #0
	beq	.L1716
	mov	x1, #-1
	add	x0, x0, x1
	mov	x1, #48
	add	x1, x19, x1
	str	x0, [x1]
	b	.L1714
.L1716:
	mov	x0, #72
	add	x19, x19, x0
	b	.L1713
.L1717:
	mov	x0, #-72
	add	x0, x19, x0
.L1718:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1720
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1718
.L1720:
	mov	x1, #8
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #10
	add	x1, x1, x2
	str	x1, [x0]
.L1721:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1726
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L1723:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1725
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1723
.L1725:
	mov	x0, x2
	b	.L1721
.L1726:
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #112
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1727:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1729
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1727
.L1729:
	mov	x1, #64
	add	x0, x0, x1
.L1730:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1732
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1730
.L1732:
	mov	x1, #-64
	add	x0, x0, x1
.L1733:
	ldr	x1, [x0]
	mov	x2, #64
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1754
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
.L1735:
	cmp	w1, #0
	beq	.L1737
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1735
.L1737:
	mov	x1, #72
	add	x0, x0, x1
.L1738:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1740
	mov	x1, #72
	add	x0, x0, x1
	b	.L1738
.L1740:
	mov	x1, #-72
	add	x0, x0, x1
.L1741:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1733
	mov	x1, #64
	add	x0, x0, x1
.L1743:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1745
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1743
.L1745:
	mov	x0, x2
.L1746:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1753
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #8
	sub	x0, x0, x1
.L1748:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1752
.L1749:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1751
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1749
.L1751:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #80
	add	x0, x0, x1
	b	.L1746
.L1752:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1748
.L1753:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L1741
.L1754:
	mov	x0, x2
.L1755:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1757
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1755
.L1757:
	mov	x1, #-64
	add	x1, x0, x1
.L1758:
	ldr	x0, [x1]
	mov	x2, #64
	add	x2, x1, x2
	cmp	w0, #0
	beq	.L1798
	mov	x2, #-1
	add	x0, x0, x2
	str	x0, [x1]
	mov	x0, #64
	add	x0, x1, x0
	ldr	x0, [x0]
	mov	x2, #1
	add	x0, x0, x2
	mov	x2, #64
	add	x2, x1, x2
	str	x0, [x2]
	mov	x0, #72
	add	x0, x1, x0
.L1760:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1768
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L1762:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1764
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1762
.L1764:
	mov	x0, x2
.L1765:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1767
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1765
.L1767:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1760
.L1768:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1769:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1774
	mov	x1, #48
	add	x0, x0, x1
.L1771:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1773
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1771
.L1773:
	mov	x1, #-120
	add	x0, x0, x1
	b	.L1769
.L1774:
	mov	x1, #72
	add	x0, x0, x1
.L1775:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1777
	mov	x1, #72
	add	x0, x0, x1
	b	.L1775
.L1777:
	mov	x1, #-72
	add	x1, x0, x1
.L1778:
	ldr	x2, [x1]
	mov	x0, #64
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1794
.L1779:
	mov	x3, #8
	add	x3, x1, x3
	ldr	x3, [x3]
	cmp	w3, #0
	beq	.L1781
	mov	x4, #-1
	add	x3, x3, x4
	mov	x4, #8
	add	x4, x1, x4
	str	x3, [x4]
	b	.L1779
.L1781:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
.L1782:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1790
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	sub	x0, x0, x1
.L1784:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1786
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1784
.L1786:
	mov	x0, x2
.L1787:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1789
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1787
.L1789:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1782
.L1790:
	mov	x1, #-56
	add	x0, x0, x1
.L1791:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1793
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1791
.L1793:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x1, x0, x1
	b	.L1778
.L1794:
	mov	x0, #64
	add	x0, x1, x0
	ldr	x0, [x0]
	mov	x2, #-1
	add	x0, x0, x2
	mov	x2, #64
	add	x2, x1, x2
	str	x0, [x2]
.L1795:
	mov	x0, #24
	add	x0, x1, x0
	ldr	x0, [x0]
	cmp	w0, #0
	beq	.L1797
	mov	x2, #-1
	add	x0, x0, x2
	mov	x2, #24
	add	x2, x1, x2
	str	x0, [x2]
	b	.L1795
.L1797:
	mov	x2, #1
	add	x0, x0, x2
	mov	x2, #24
	add	x2, x1, x2
	str	x0, [x2]
	b	.L1758
.L1798:
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1800:
	ldr	x1, [x0]
	mov	x2, #-64
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1802
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-64
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1800
.L1802:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1804:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1903
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1806:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1811
	mov	x1, #48
	add	x0, x0, x1
.L1808:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1810
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1808
.L1810:
	mov	x1, #24
	add	x0, x0, x1
	b	.L1806
.L1811:
	mov	x1, #-72
	add	x0, x0, x1
.L1812:
	ldr	x1, [x0]
	mov	x2, #8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1828
.L1813:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L1815
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L1813
.L1815:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	add	x1, x0, x1
.L1816:
	ldr	x2, [x1]
	mov	x0, #56
	sub	x0, x1, x0
	cmp	w2, #0
	bne	.L1820
.L1817:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1819
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1817
.L1819:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1812
.L1820:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #-64
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1821:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1823
	mov	x2, #-8
	add	x2, x0, x2
	ldr	x2, [x2]
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #-8
	add	x3, x0, x3
	str	x2, [x3]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1821
.L1823:
	mov	x0, x2
.L1824:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1826
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1824
.L1826:
	mov	x1, #64
	add	x0, x0, x1
	mov	x1, x0
	b	.L1816
.L1828:
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x1, #8
	add	x1, x2, x1
	ldr	x1, [x1]
	mov	x3, #5
	add	x1, x1, x3
	mov	x3, #8
	add	x2, x2, x3
	str	x1, [x2]
.L1830:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1835
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L1832:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1834
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1832
.L1834:
	mov	x0, x2
	b	.L1830
.L1835:
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #256
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #208
	add	x0, x0, x1
.L1836:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1838
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1836
.L1838:
	mov	x1, #72
	add	x0, x0, x1
.L1839:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1889
	mov	x1, #48
	add	x0, x0, x1
.L1841:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1843
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1841
.L1843:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	sub	x1, x0, x1
.L1844:
	ldr	x2, [x1]
	mov	x0, #64
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1860
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #48
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L1846:
	ldr	x1, [x0]
	mov	x2, #-64
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1848
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-64
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1846
.L1848:
	mov	x0, x2
.L1849:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1859
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1851:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1858
.L1852:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1854
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1852
.L1854:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1855:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1857
	mov	x1, #72
	add	x0, x0, x1
	b	.L1855
.L1857:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1849
.L1858:
	mov	x1, #72
	sub	x0, x0, x1
	b	.L1851
.L1859:
	mov	x1, x0
	b	.L1844
.L1860:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1861:
	ldr	x1, [x0]
	mov	x2, #-64
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1863
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-64
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1861
.L1863:
	mov	x17, x0
	mov	x0, x1
	mov	x1, x17
	mov	x17, x2
	mov	x2, x0
	mov	x0, x17
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1865:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1882
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L1867:
	ldr	x1, [x0]
	mov	x2, #-48
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1869
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #-48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1867
.L1869:
	mov	x0, x2
.L1870:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1865
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1872:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1881
.L1873:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1875
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1873
.L1875:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1876:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1880
.L1877:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1879
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1877
.L1879:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1870
.L1880:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1876
.L1881:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1872
.L1882:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L1883:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1888
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L1885:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1887
	mov	x1, #72
	add	x0, x0, x1
	b	.L1885
.L1887:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L1883
.L1888:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1839
.L1889:
	mov	x1, #-72
	add	x0, x0, x1
.L1890:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1902
.L1891:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1893
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1891
.L1893:
	mov	x1, #8
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #4
	add	x2, x1, x2
	str	x2, [x0]
	mov	x2, #5
	add	x1, x1, x2
	str	x1, [x0]
.L1894:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1899
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
.L1896:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1898
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1896
.L1898:
	mov	x0, x2
	b	.L1894
.L1899:
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #256
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #208
	add	x0, x0, x1
.L1900:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1804
	mov	x1, #72
	sub	x0, x0, x1
	b	.L1900
.L1902:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1890
.L1903:
	mov	x1, #24
	add	x0, x0, x1
	b	.L34
.L1904:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L41
.L1905:
	mov	w0, #0
	ldr	x19, [x29, 4120]
	ldr	x20, [x29, 4112]
	ldp	x29, x30, [sp], 16
	mov	x16, #4112
	add	sp, sp, x16
	ret
.L1907:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
