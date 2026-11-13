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
	bne	.L1890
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
	add	x2, x0, x1
	ldr	x0, [x2]
	mov	x1, #5
	add	x0, x0, x1
	str	x0, [x2]
.L21:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L26
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L24:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L21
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
	b	.L24
.L26:
	mov	x0, #56
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #272
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #136
	add	x2, x2, x0
	mov	x1, x2
.L28:
	ldr	x0, [x1]
	cmp	w0, #0
	beq	.L30
	mov	x0, #-72
	add	x1, x1, x0
	b	.L28
.L30:
	mov	x2, x1
	mov	x0, #24
	add	x0, x2, x0
	mov	x1, x2
.L33:
	mov	x2, #24
	add	x2, x1, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L35
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #24
	add	x3, x1, x3
	str	x2, [x3]
	b	.L33
.L35:
	mov	x17, x1
	mov	x1, x2
	mov	x2, x17
	mov	x3, #1
	add	x1, x1, x3
	mov	x3, #24
	add	x2, x2, x3
	str	x1, [x2]
.L37:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1888
	mov	x1, #48
	add	x0, x0, x1
.L39:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L43
.L40:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L42
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L40
.L42:
	mov	x1, #72
	add	x0, x0, x1
	b	.L39
.L43:
	mov	x1, #-72
	add	x0, x0, x1
.L44:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1887
.L45:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L47
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L45
.L47:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x0, [x2]
	mov	x1, #4
	add	x0, x0, x1
	str	x0, [x2]
.L48:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L53
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L51:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L48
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
	b	.L51
.L53:
	mov	x1, #48
	add	x3, x2, x1
	ldr	x1, [x3]
	mov	x4, #1
	add	x1, x1, x4
	str	x1, [x3]
	mov	x1, #7
	add	x0, x0, x1
	str	x0, [x2]
.L54:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L59
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L57:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L54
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
	b	.L57
.L59:
	mov	x0, #48
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #80
	sub	x0, x2, x0
.L60:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L62
	mov	x1, #-72
	add	x0, x0, x1
	b	.L60
.L62:
	mov	x1, #24
	add	x1, x0, x1
.L63:
	ldr	x0, [x1]
	mov	x2, #48
	add	x19, x1, x2
	cmp	w0, #0
	beq	.L1695
.L64:
	cmp	w0, #0
	bne	.L1694
.L65:
	ldr	x0, [x19]
	cmp	w0, #0
	beq	.L73
	mov	x0, #56
	add	x0, x19, x0
.L67:
	ldr	x1, [x0]
	mov	x2, #-48
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L69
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
	b	.L67
.L69:
	mov	x0, x2
.L70:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L72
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
	b	.L70
.L72:
	mov	x1, #64
	add	x19, x0, x1
	b	.L65
.L73:
	mov	x0, #-72
	add	x0, x19, x0
.L74:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L76
	mov	x1, #-72
	add	x0, x0, x1
	b	.L74
.L76:
	mov	x1, #72
	add	x0, x0, x1
.L77:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L85
	mov	x1, #64
	add	x0, x0, x1
.L79:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L81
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
	b	.L79
.L81:
	mov	x0, x2
.L82:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L84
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
	b	.L82
.L84:
	mov	x1, #64
	add	x0, x0, x1
	b	.L77
.L85:
	mov	x1, #-72
	add	x0, x0, x1
.L86:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L88
	mov	x1, #72
	sub	x0, x0, x1
	b	.L86
.L88:
	mov	x1, #56
	add	x0, x0, x1
.L89:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L91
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
	b	.L89
.L91:
	mov	x0, x2
.L92:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L94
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
	b	.L92
.L94:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L95:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L120
.L96:
	ldr	x2, [x0]
	mov	x1, #72
	add	x1, x0, x1
	cmp	w2, #0
	beq	.L98
	mov	x0, x1
	b	.L96
.L98:
	mov	x1, #1
	add	x1, x2, x1
	str	x1, [x0]
.L99:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L119
.L100:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L118
.L101:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L117
.L102:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L116
.L103:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L115
.L104:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L114
.L105:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L113
.L106:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L112
.L107:
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L111
.L108:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L110
	mov	x1, #-72
	add	x0, x0, x1
	b	.L108
.L110:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L95
.L111:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L107
.L112:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L106
.L113:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L105
.L114:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L104
.L115:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L103
.L116:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L102
.L117:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L101
.L118:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L100
.L119:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L99
.L120:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L121:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L123
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L121
.L123:
	mov	x1, #-72
	add	x0, x0, x1
.L124:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L126
	mov	x1, #-72
	add	x0, x0, x1
	b	.L124
.L126:
	mov	x1, #72
	add	x0, x0, x1
.L127:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L156
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L129:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L131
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
	b	.L129
.L131:
	mov	x0, x2
.L132:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L145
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
.L134:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L142
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L136:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L138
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
	b	.L136
.L138:
	mov	x0, x2
.L139:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L141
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
	b	.L139
.L141:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L134
.L142:
	mov	x1, #-64
	add	x0, x0, x1
.L143:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L132
	mov	x1, #-72
	add	x0, x0, x1
	b	.L143
.L145:
	mov	x1, #72
	add	x0, x0, x1
.L146:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L148
	mov	x1, #72
	add	x0, x0, x1
	b	.L146
.L148:
	mov	x1, #72
	sub	x0, x0, x1
.L149:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L153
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
	mov	x1, #-80
	add	x0, x0, x1
	b	.L149
.L153:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L155
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L153
.L155:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L127
.L156:
	mov	x1, #-72
	add	x0, x0, x1
.L157:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L173
.L158:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L160
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L158
.L160:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L161:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L169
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
.L163:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L165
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
	b	.L163
.L165:
	mov	x0, x2
.L166:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L168
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L166
.L168:
	mov	x1, #32
	add	x0, x0, x1
	b	.L161
.L169:
	mov	x1, #-24
	add	x0, x0, x1
.L170:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L172
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L170
.L172:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L157
.L173:
	mov	x1, #72
	add	x0, x0, x1
.L174:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L176
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L174
.L176:
	mov	x1, #-72
	add	x0, x0, x1
.L177:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L179
	mov	x1, #-72
	add	x0, x0, x1
	b	.L177
.L179:
	mov	x1, #72
	add	x0, x0, x1
.L180:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L209
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L182:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L184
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
	b	.L182
.L184:
	mov	x0, x2
.L185:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L198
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
.L187:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L195
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x0, x0, x1
.L189:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L191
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
	b	.L189
.L191:
	mov	x0, x2
.L192:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L194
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
	b	.L192
.L194:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L187
.L195:
	mov	x1, #-64
	add	x0, x0, x1
.L196:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L185
	mov	x1, #-72
	add	x0, x0, x1
	b	.L196
.L198:
	mov	x1, #72
	add	x0, x0, x1
.L199:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L201
	mov	x1, #72
	add	x0, x0, x1
	b	.L199
.L201:
	mov	x1, #-72
	add	x0, x0, x1
.L202:
	ldr	x1, [x0]
	mov	x2, #16
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L206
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
	mov	x1, #-88
	add	x0, x0, x1
	b	.L202
.L206:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L208
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L206
.L208:
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
	b	.L180
.L209:
	mov	x1, #-72
	add	x0, x0, x1
.L210:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L226
.L211:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L213
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L211
.L213:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L214:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L222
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
.L216:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L218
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
	b	.L216
.L218:
	mov	x0, x2
.L219:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L221
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L219
.L221:
	mov	x1, #32
	add	x0, x0, x1
	b	.L214
.L222:
	mov	x1, #-24
	add	x0, x0, x1
.L223:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L225
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L223
.L225:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L210
.L226:
	mov	x1, #72
	add	x0, x0, x1
.L227:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L232
	mov	x1, #32
	add	x0, x0, x1
.L229:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L231
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L229
.L231:
	mov	x1, #40
	add	x0, x0, x1
	b	.L227
.L232:
	mov	x1, #-72
	add	x0, x0, x1
.L233:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L235
	mov	x1, #-72
	add	x0, x0, x1
	b	.L233
.L235:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L236:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L243
.L237:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L239
	mov	x1, #72
	add	x0, x0, x1
	b	.L237
.L239:
	mov	x1, #-72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	sub	x0, x0, x1
.L240:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L242
	mov	x1, #-72
	add	x0, x0, x1
	b	.L240
.L242:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L236
.L243:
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
.L244:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L246
	mov	x1, #72
	sub	x0, x0, x1
	b	.L244
.L246:
	mov	x1, #72
	add	x0, x0, x1
.L247:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L297
	mov	x1, #24
	add	x0, x0, x1
.L249:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L251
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
	b	.L249
.L251:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L253:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #32
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L268
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L255:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L257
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
	b	.L255
.L257:
	mov	x0, x2
.L258:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L253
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
.L260:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L267
.L261:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L263
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L261
.L263:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L264:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L266
	mov	x1, #72
	add	x0, x0, x1
	b	.L264
.L266:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L258
.L267:
	mov	x1, #72
	sub	x0, x0, x1
	b	.L260
.L268:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L269:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L271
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
	b	.L269
.L271:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L273:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L290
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
.L275:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L277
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
	b	.L275
.L277:
	mov	x0, x2
.L278:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L273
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
.L280:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L289
.L281:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L283
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L281
.L283:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L284:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L288
.L285:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L287
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L285
.L287:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L278
.L288:
	mov	x1, #72
	add	x0, x0, x1
	b	.L284
.L289:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L280
.L290:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L291:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L296
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L293:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L295
	mov	x1, #72
	add	x0, x0, x1
	b	.L293
.L295:
	mov	x1, #64
	sub	x0, x0, x1
	b	.L291
.L296:
	mov	x1, #64
	add	x0, x0, x1
	b	.L247
.L297:
	mov	x1, #-72
	add	x0, x0, x1
.L298:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L300
	mov	x1, #-72
	add	x0, x0, x1
	b	.L298
.L300:
	mov	x1, #-56
	add	x0, x0, x1
.L301:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L303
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
	b	.L301
.L303:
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
.L304:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L306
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
	b	.L304
.L306:
	mov	x0, x2
.L307:
	ldr	x1, [x0]
	mov	x2, #16
	add	x2, x0, x2
	cmp	w1, #0
	bne	.L1691
.L308:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L1461
	mov	x0, #-56
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #64
	sub	x0, x2, x0
.L310:
	ldr	x2, [x0]
	mov	x1, #8
	add	x1, x0, x1
	cmp	w2, #0
	beq	.L315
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
.L312:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L314
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L312
.L314:
	mov	x0, x1
	b	.L310
.L315:
	mov	x0, x1
.L316:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L321
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x0, x0, x1
.L318:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L320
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
	b	.L318
.L320:
	mov	x1, #24
	add	x0, x0, x1
	b	.L316
.L321:
	mov	x1, #104
	add	x0, x0, x1
.L322:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L330
.L323:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L329
.L324:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L328
.L325:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L327
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L325
.L327:
	mov	x1, #72
	add	x0, x0, x1
	b	.L322
.L328:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L324
.L329:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L323
.L330:
	mov	x1, #-72
	add	x0, x0, x1
.L331:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1460
.L332:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L334
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L332
.L334:
	mov	x1, #72
	add	x0, x0, x1
.L335:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L343
	mov	x1, #40
	add	x0, x0, x1
.L337:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L339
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
	b	.L337
.L339:
	mov	x0, x2
.L340:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L342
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
	b	.L340
.L342:
	mov	x1, #64
	add	x0, x0, x1
	b	.L335
.L343:
	mov	x1, #-72
	add	x0, x0, x1
.L344:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L346
	mov	x1, #-72
	add	x0, x0, x1
	b	.L344
.L346:
	mov	x1, #72
	add	x0, x0, x1
.L347:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L352
	mov	x1, #16
	add	x0, x0, x1
.L349:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L351
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L349
.L351:
	mov	x1, #56
	add	x0, x0, x1
	b	.L347
.L352:
	mov	x1, #-72
	add	x0, x0, x1
.L353:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L355
	mov	x1, #-72
	add	x0, x0, x1
	b	.L353
.L355:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L356:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L381
.L357:
	ldr	x2, [x0]
	mov	x1, #72
	add	x1, x0, x1
	cmp	w2, #0
	beq	.L359
	mov	x0, x1
	b	.L357
.L359:
	mov	x1, #1
	add	x1, x2, x1
	str	x1, [x0]
.L360:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L380
.L361:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L379
.L362:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L378
.L363:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L377
.L364:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L376
.L365:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L375
.L366:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L374
.L367:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L373
.L368:
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L372
.L369:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L371
	mov	x1, #-72
	add	x0, x0, x1
	b	.L369
.L371:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L356
.L372:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L368
.L373:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L367
.L374:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L366
.L375:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L365
.L376:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L364
.L377:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L363
.L378:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L362
.L379:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L361
.L380:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L360
.L381:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L382:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L384
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L382
.L384:
	mov	x1, #72
	sub	x0, x0, x1
.L385:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L387
	mov	x1, #-72
	add	x0, x0, x1
	b	.L385
.L387:
	mov	x1, #72
	add	x0, x0, x1
.L388:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L417
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L390:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L392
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
	b	.L390
.L392:
	mov	x0, x2
.L393:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L406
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
.L395:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L403
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L397:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L399
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L397
.L399:
	mov	x1, #16
	sub	x0, x0, x1
.L400:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L402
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
	b	.L400
.L402:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L395
.L403:
	mov	x1, #-64
	add	x0, x0, x1
.L404:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L393
	mov	x1, #-72
	add	x0, x0, x1
	b	.L404
.L406:
	mov	x1, #72
	add	x0, x0, x1
.L407:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L409
	mov	x1, #72
	add	x0, x0, x1
	b	.L407
.L409:
	mov	x1, #-72
	add	x0, x0, x1
.L410:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L414
.L411:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L413
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L411
.L413:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L410
.L414:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L416
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L414
.L416:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L388
.L417:
	mov	x1, #-72
	add	x0, x0, x1
.L418:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L434
.L419:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L421
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L419
.L421:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x0, x0, x1
.L422:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L430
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
.L424:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L426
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
	b	.L424
.L426:
	mov	x0, x2
.L427:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L429
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L427
.L429:
	mov	x1, #24
	add	x0, x0, x1
	b	.L422
.L430:
	mov	x1, #-16
	add	x0, x0, x1
.L431:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L433
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L431
.L433:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L418
.L434:
	mov	x1, #72
	add	x0, x0, x1
.L435:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L443
	mov	x1, #48
	add	x0, x0, x1
.L437:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L439
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L437
.L439:
	mov	x1, #-40
	add	x0, x0, x1
.L440:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L442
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
	b	.L440
.L442:
	mov	x1, #64
	add	x0, x0, x1
	b	.L435
.L443:
	mov	x1, #-72
	add	x0, x0, x1
.L444:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L446
	mov	x1, #-72
	add	x0, x0, x1
	b	.L444
.L446:
	mov	x1, #72
	add	x0, x0, x1
.L447:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L449
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L447
.L449:
	mov	x1, #-72
	add	x0, x0, x1
.L450:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L452
	mov	x1, #-72
	add	x0, x0, x1
	b	.L450
.L452:
	mov	x1, #72
	add	x0, x0, x1
.L453:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L482
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L455:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L457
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
	b	.L455
.L457:
	mov	x0, x2
.L458:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L471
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
.L460:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L468
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L462:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L464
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
	b	.L462
.L464:
	mov	x0, x2
.L465:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L467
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
	b	.L465
.L467:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L460
.L468:
	mov	x1, #-64
	add	x0, x0, x1
.L469:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L458
	mov	x1, #-72
	add	x0, x0, x1
	b	.L469
.L471:
	mov	x1, #72
	add	x0, x0, x1
.L472:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L474
	mov	x1, #72
	add	x0, x0, x1
	b	.L472
.L474:
	mov	x1, #-72
	add	x0, x0, x1
.L475:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L479
.L476:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L478
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L476
.L478:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L475
.L479:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L481
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L479
.L481:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L453
.L482:
	mov	x1, #-72
	add	x0, x0, x1
.L483:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L499
.L484:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L486
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L484
.L486:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L487:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L495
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
.L489:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L491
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
	b	.L489
.L491:
	mov	x0, x2
.L492:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L494
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L492
.L494:
	mov	x1, #32
	add	x0, x0, x1
	b	.L487
.L495:
	mov	x1, #-24
	add	x0, x0, x1
.L496:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L498
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L496
.L498:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L483
.L499:
	mov	x1, #72
	add	x0, x0, x1
.L500:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L505
	mov	x1, #32
	add	x0, x0, x1
.L502:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L504
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L502
.L504:
	mov	x1, #40
	add	x0, x0, x1
	b	.L500
.L505:
	mov	x1, #-72
	add	x0, x0, x1
.L506:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L508
	mov	x1, #-72
	add	x0, x0, x1
	b	.L506
.L508:
	mov	x1, #72
	add	x0, x0, x1
.L509:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L514
	mov	x1, #24
	add	x0, x0, x1
.L511:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L513
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L511
.L513:
	mov	x1, #48
	add	x0, x0, x1
	b	.L509
.L514:
	mov	x1, #-72
	add	x0, x0, x1
.L515:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L517
	mov	x1, #-72
	add	x0, x0, x1
	b	.L515
.L517:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #8
	add	x2, x1, x2
	str	x2, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L518:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L525
.L519:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L521
	mov	x1, #72
	add	x0, x0, x1
	b	.L519
.L521:
	mov	x1, #-72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	sub	x0, x0, x1
.L522:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L524
	mov	x1, #-72
	add	x0, x0, x1
	b	.L522
.L524:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L518
.L525:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L526:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L534
	mov	x1, #64
	add	x0, x0, x1
.L528:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L530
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
	b	.L528
.L530:
	mov	x0, x2
.L531:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L533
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
	b	.L531
.L533:
	mov	x1, #64
	add	x0, x0, x1
	b	.L526
.L534:
	mov	x1, #-72
	add	x0, x0, x1
.L535:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L537
	mov	x1, #-72
	add	x0, x0, x1
	b	.L535
.L537:
	mov	x1, #72
	add	x0, x0, x1
.L538:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L542
.L539:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L541
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L539
.L541:
	mov	x1, #72
	add	x0, x0, x1
	b	.L538
.L542:
	mov	x1, #-72
	add	x0, x0, x1
.L543:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L545
	mov	x1, #-72
	add	x0, x0, x1
	b	.L543
.L545:
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L546:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L548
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
	b	.L546
.L548:
	mov	x1, #8
	add	x0, x0, x1
.L549:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L557
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x0, x0, x1
.L551:
	ldr	x1, [x0]
	mov	x2, #40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L553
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
	b	.L551
.L553:
	mov	x0, x2
.L554:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L556
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L554
.L556:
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
	b	.L549
.L557:
	mov	x1, #-8
	add	x0, x0, x1
.L558:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L560
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L558
.L560:
	mov	x1, #-40
	add	x0, x0, x1
.L561:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1459
.L562:
	mov	x2, #48
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L564
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #48
	add	x3, x0, x3
	str	x2, [x3]
	b	.L562
.L564:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L565:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L567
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
	b	.L565
.L567:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L569:
	ldr	x1, [x0]
	mov	x2, #32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L699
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
.L571:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L621
	mov	x1, #16
	add	x0, x0, x1
.L573:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L575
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
	b	.L573
.L575:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L577:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #24
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L592
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #16
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L579:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L581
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
	b	.L579
.L581:
	mov	x0, x2
.L582:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L577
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
.L584:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L591
.L585:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L587
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L585
.L587:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L588:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L590
	mov	x1, #72
	add	x0, x0, x1
	b	.L588
.L590:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L582
.L591:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L584
.L592:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L593:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L595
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
	b	.L593
.L595:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L597:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L614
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
.L599:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L601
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
	b	.L599
.L601:
	mov	x0, x2
.L602:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L597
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
.L604:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L613
.L605:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L607
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L605
.L607:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L608:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L612
.L609:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L611
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L609
.L611:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L602
.L612:
	mov	x1, #72
	add	x0, x0, x1
	b	.L608
.L613:
	mov	x1, #72
	sub	x0, x0, x1
	b	.L604
.L614:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L615:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L620
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L617:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L619
	mov	x1, #72
	add	x0, x0, x1
	b	.L617
.L619:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L615
.L620:
	mov	x1, #64
	add	x0, x0, x1
	b	.L571
.L621:
	mov	x1, #-72
	add	x0, x0, x1
.L622:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L624
	mov	x1, #-72
	add	x0, x0, x1
	b	.L622
.L624:
	mov	x1, #32
	add	x0, x0, x1
.L625:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L627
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
	b	.L625
.L627:
	mov	x0, x2
.L628:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L661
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
.L630:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L638
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L632:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L634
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
	b	.L632
.L634:
	mov	x0, x2
.L635:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L637
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L635
.L637:
	mov	x1, #64
	add	x0, x0, x1
	b	.L630
.L638:
	mov	x1, #64
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L639:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L642
.L640:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L628
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L640
.L642:
	mov	x1, #8
	add	x0, x0, x1
.L643:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L652
.L644:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L648
.L645:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L647
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L645
.L647:
	mov	x1, #96
	sub	x0, x0, x1
	b	.L639
.L648:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L649:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L651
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
	b	.L649
.L651:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L644
.L652:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #40
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L653:
	ldr	x2, [x0]
	mov	x1, x0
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
	b	.L643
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
	b	.L653
.L661:
	mov	x1, #24
	add	x0, x0, x1
.L662:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L664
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
	b	.L662
.L664:
	mov	x0, x2
.L665:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L569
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
.L667:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L675
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	add	x0, x0, x1
.L669:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L671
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
	b	.L669
.L671:
	mov	x0, x2
.L672:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L674
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L672
.L674:
	mov	x1, #64
	add	x0, x0, x1
	b	.L667
.L675:
	mov	x1, #64
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L676:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L698
	mov	x1, #8
	add	x0, x0, x1
.L678:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #16
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L688
.L679:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L684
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
.L681:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L683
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
	b	.L681
.L683:
	mov	x1, #8
	add	x0, x0, x1
	b	.L679
.L684:
	mov	x1, #-8
	add	x0, x0, x1
.L685:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L687
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L685
.L687:
	mov	x1, #-88
	add	x0, x0, x1
	b	.L676
.L688:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #40
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L689:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L694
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
.L691:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L693
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L691
.L693:
	mov	x1, #8
	add	x0, x0, x1
	b	.L689
.L694:
	mov	x1, #-8
	add	x0, x0, x1
.L695:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L697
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
	b	.L695
.L697:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L678
.L698:
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L665
.L699:
	mov	x0, x2
.L700:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L702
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
	b	.L700
.L702:
	mov	x0, x2
.L703:
	ldr	x2, [x0]
	mov	x1, #72
	add	x1, x0, x1
	cmp	w2, #0
	bne	.L1434
.L704:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	bne	.L1433
.L705:
	mov	x2, #24
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	bne	.L1432
.L706:
	mov	x2, #32
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L708
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #32
	add	x3, x0, x3
	str	x2, [x3]
	b	.L706
.L708:
	mov	x0, x1
.L709:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L715
.L710:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L714
.L711:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L713
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L711
.L713:
	mov	x1, #72
	add	x0, x0, x1
	b	.L709
.L714:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L710
.L715:
	mov	x1, #-72
	add	x0, x0, x1
.L716:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L718
	mov	x1, #-72
	add	x0, x0, x1
	b	.L716
.L718:
	mov	x1, #72
	add	x0, x0, x1
.L719:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L727
	mov	x1, #40
	add	x0, x0, x1
.L721:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L723
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L721
.L723:
	mov	x1, #-32
	add	x0, x0, x1
.L724:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L726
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
	b	.L724
.L726:
	mov	x1, #64
	add	x0, x0, x1
	b	.L719
.L727:
	mov	x1, #-72
	add	x0, x0, x1
.L728:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L730
	mov	x1, #-72
	add	x0, x0, x1
	b	.L728
.L730:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L731:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L756
.L732:
	ldr	x2, [x0]
	mov	x1, #72
	add	x1, x0, x1
	cmp	w2, #0
	beq	.L734
	mov	x0, x1
	b	.L732
.L734:
	mov	x1, #1
	add	x1, x2, x1
	str	x1, [x0]
.L735:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L755
.L736:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L754
.L737:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L753
.L738:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L752
.L739:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L751
.L740:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L750
.L741:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L749
.L742:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L748
.L743:
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L747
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
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L731
.L747:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L743
.L748:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L742
.L749:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L741
.L750:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L740
.L751:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L739
.L752:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L738
.L753:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L737
.L754:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L736
.L755:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L735
.L756:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L757:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L759
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L757
.L759:
	mov	x1, #-72
	add	x0, x0, x1
.L760:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L762
	mov	x1, #-72
	add	x0, x0, x1
	b	.L760
.L762:
	mov	x1, #72
	add	x0, x0, x1
.L763:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L792
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L765:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L767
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
	b	.L765
.L767:
	mov	x0, x2
.L768:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L781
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
.L770:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L778
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L772:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L774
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
	b	.L772
.L774:
	mov	x0, x2
.L775:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L777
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
	b	.L775
.L777:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L770
.L778:
	mov	x1, #-64
	add	x0, x0, x1
.L779:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L768
	mov	x1, #-72
	add	x0, x0, x1
	b	.L779
.L781:
	mov	x1, #72
	add	x0, x0, x1
.L782:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L784
	mov	x1, #72
	add	x0, x0, x1
	b	.L782
.L784:
	mov	x1, #72
	sub	x0, x0, x1
.L785:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L789
.L786:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L788
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L786
.L788:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L785
.L789:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L791
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L789
.L791:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L763
.L792:
	mov	x1, #-72
	add	x0, x0, x1
.L793:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L809
.L794:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L796
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L794
.L796:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x0, x0, x1
.L797:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L805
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
.L799:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L801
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
	b	.L799
.L801:
	mov	x0, x2
.L802:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L804
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L802
.L804:
	mov	x1, #24
	add	x0, x0, x1
	b	.L797
.L805:
	mov	x1, #-16
	add	x0, x0, x1
.L806:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L808
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L806
.L808:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L793
.L809:
	mov	x1, #72
	add	x0, x0, x1
.L810:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L815
	mov	x1, #24
	add	x0, x0, x1
.L812:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L814
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L812
.L814:
	mov	x1, #48
	add	x0, x0, x1
	b	.L810
.L815:
	mov	x1, #-72
	add	x0, x0, x1
.L816:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1431
.L817:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L819
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L817
.L819:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L820:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L827
.L821:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L823
	mov	x1, #72
	add	x0, x0, x1
	b	.L821
.L823:
	mov	x1, #-72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	sub	x0, x0, x1
.L824:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L826
	mov	x1, #-72
	add	x0, x0, x1
	b	.L824
.L826:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L820
.L827:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L828:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L878
	mov	x1, #24
	add	x0, x0, x1
.L830:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L832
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
	b	.L830
.L832:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L834:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #32
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L849
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L836:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L838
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
	b	.L836
.L838:
	mov	x0, x2
.L839:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L834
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
.L841:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L848
.L842:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L844
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L842
.L844:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L845:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L847
	mov	x1, #72
	add	x0, x0, x1
	b	.L845
.L847:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L839
.L848:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L841
.L849:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L850:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L852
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
	b	.L850
.L852:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L854:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L871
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
.L856:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L858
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
	b	.L856
.L858:
	mov	x0, x2
.L859:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L854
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
.L861:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L870
.L862:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L864
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L862
.L864:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L865:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L869
.L866:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L868
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L866
.L868:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L859
.L869:
	mov	x1, #72
	add	x0, x0, x1
	b	.L865
.L870:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L861
.L871:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L872:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L877
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L874:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L876
	mov	x1, #72
	add	x0, x0, x1
	b	.L874
.L876:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L872
.L877:
	mov	x1, #64
	add	x0, x0, x1
	b	.L828
.L878:
	mov	x1, #-72
	add	x0, x0, x1
.L879:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L881
	mov	x1, #-72
	add	x0, x0, x1
	b	.L879
.L881:
	mov	x1, #24
	add	x0, x0, x1
.L882:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L884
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
	b	.L882
.L884:
	mov	x0, x2
.L885:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L916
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
.L887:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L895
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x0, x0, x1
.L889:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L891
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
	b	.L889
.L891:
	mov	x0, x2
.L892:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L894
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L892
.L894:
	mov	x1, #64
	add	x0, x0, x1
	b	.L887
.L895:
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L896:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L885
	mov	x1, #8
	add	x0, x0, x1
.L898:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #16
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L907
.L899:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L903
.L900:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L902
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L900
.L902:
	mov	x1, #-104
	add	x0, x0, x1
	b	.L896
.L903:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #-8
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L904:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L906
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
	b	.L904
.L906:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L899
.L907:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #8
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L908:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L912
.L909:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L911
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
	b	.L909
.L911:
	mov	x1, #-24
	add	x0, x0, x1
	b	.L898
.L912:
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
.L913:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L915
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L913
.L915:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L908
.L916:
	mov	x1, #32
	add	x0, x0, x1
.L917:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L919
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
	b	.L917
.L919:
	mov	x0, x2
.L920:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #72
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1398
.L921:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L929
.L922:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L928
.L923:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L927
.L924:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L926
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L924
.L926:
	mov	x1, #72
	add	x0, x0, x1
	b	.L921
.L927:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L923
.L928:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L922
.L929:
	mov	x1, #-72
	add	x0, x0, x1
.L930:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1397
.L931:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1396
.L932:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L934
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L932
.L934:
	mov	x1, #72
	add	x0, x0, x1
.L935:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L943
	mov	x1, #56
	add	x0, x0, x1
.L937:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L939
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L937
.L939:
	mov	x1, #-48
	add	x0, x0, x1
.L940:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L942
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
	b	.L940
.L942:
	mov	x1, #64
	add	x0, x0, x1
	b	.L935
.L943:
	mov	x1, #-72
	add	x0, x0, x1
.L944:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L946
	mov	x1, #-72
	add	x0, x0, x1
	b	.L944
.L946:
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L947:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L949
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
	b	.L947
.L949:
	mov	x1, #16
	add	x0, x0, x1
.L950:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L958
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x0, x0, x1
.L952:
	ldr	x1, [x0]
	mov	x2, #40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L954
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
	b	.L952
.L954:
	mov	x0, x2
.L955:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L957
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L955
.L957:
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
	b	.L950
.L958:
	mov	x1, #-16
	add	x0, x0, x1
.L959:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L961
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L959
.L961:
	mov	x1, #-40
	add	x0, x0, x1
.L962:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L964
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L962
.L964:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L965:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L967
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
	b	.L965
.L967:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L969:
	ldr	x1, [x0]
	mov	x2, #32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1106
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
.L971:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1021
	mov	x1, #24
	add	x0, x0, x1
.L973:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L975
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
	b	.L973
.L975:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L977:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #16
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L992
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L979:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L981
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
	b	.L979
.L981:
	mov	x0, x2
.L982:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L977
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
.L984:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L991
.L985:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L987
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L985
.L987:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L988:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L990
	mov	x1, #72
	add	x0, x0, x1
	b	.L988
.L990:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L982
.L991:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L984
.L992:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L993:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L995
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
	b	.L993
.L995:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L997:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1014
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
.L999:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1001
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L999
.L1001:
	mov	x1, #24
	sub	x0, x0, x1
.L1002:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L997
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
.L1004:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1013
.L1005:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1007
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1005
.L1007:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1008:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1012
.L1009:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1011
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1009
.L1011:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1002
.L1012:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1008
.L1013:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1004
.L1014:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L1015:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1020
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L1017:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1019
	mov	x1, #72
	add	x0, x0, x1
	b	.L1017
.L1019:
	mov	x1, #64
	sub	x0, x0, x1
	b	.L1015
.L1020:
	mov	x1, #64
	add	x0, x0, x1
	b	.L971
.L1021:
	mov	x1, #-72
	add	x0, x0, x1
.L1022:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1024
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1022
.L1024:
	mov	x1, #24
	add	x0, x0, x1
.L1025:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1027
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
	b	.L1025
.L1027:
	mov	x0, x2
.L1028:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1069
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
.L1030:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1038
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #16
	add	x0, x0, x1
.L1032:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1034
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
	b	.L1032
.L1034:
	mov	x0, x2
.L1035:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1037
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1035
.L1037:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1030
.L1038:
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1039:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1048
.L1040:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1042
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1040
.L1042:
	mov	x1, #56
	add	x0, x0, x1
.L1043:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1045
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
	b	.L1043
.L1045:
	mov	x0, x2
.L1046:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1028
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
	b	.L1046
.L1048:
	mov	x1, #8
	add	x0, x0, x1
.L1049:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #16
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1059
.L1050:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1055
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
.L1052:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1054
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
	b	.L1052
.L1054:
	mov	x1, #8
	add	x0, x0, x1
	b	.L1050
.L1055:
	mov	x1, #-8
	add	x0, x0, x1
.L1056:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1058
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1056
.L1058:
	mov	x1, #-88
	add	x0, x0, x1
	b	.L1039
.L1059:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1060:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1065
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
.L1062:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1064
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1062
.L1064:
	mov	x1, #8
	add	x0, x0, x1
	b	.L1060
.L1065:
	mov	x1, #-8
	add	x0, x0, x1
.L1066:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1068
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
	b	.L1066
.L1068:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L1049
.L1069:
	mov	x1, #32
	add	x0, x0, x1
.L1070:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1072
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
	b	.L1070
.L1072:
	mov	x0, x2
.L1073:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1076
.L1074:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L969
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1074
.L1076:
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
.L1077:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1085
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L1079:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1081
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
	b	.L1079
.L1081:
	mov	x0, x2
.L1082:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1084
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1082
.L1084:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1077
.L1085:
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1086:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1073
	mov	x1, #8
	add	x0, x0, x1
.L1088:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1097
.L1089:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1093
.L1090:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1092
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1090
.L1092:
	mov	x1, #-96
	add	x0, x0, x1
	b	.L1086
.L1093:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1094:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1096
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
	b	.L1094
.L1096:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L1089
.L1097:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1098:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1102
.L1099:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1101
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
	b	.L1099
.L1101:
	mov	x1, #-16
	add	x0, x0, x1
	b	.L1088
.L1102:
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
.L1103:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1105
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1103
.L1105:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L1098
.L1106:
	mov	x0, x2
.L1107:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1109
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
	b	.L1107
.L1109:
	mov	x0, x2
.L1110:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1144
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1112:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1114
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1112
.L1114:
	mov	x1, #56
	add	x0, x0, x1
.L1115:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1117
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
	b	.L1115
.L1117:
	mov	x0, x2
.L1118:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1120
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
	b	.L1118
.L1120:
	mov	x1, #72
	add	x0, x0, x1
.L1121:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1123
	mov	x1, #72
	add	x0, x0, x1
	b	.L1121
.L1123:
	mov	x1, #-72
	add	x0, x0, x1
.L1124:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1110
	mov	x1, #8
	add	x0, x0, x1
.L1126:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1135
.L1127:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1131
.L1128:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1130
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1128
.L1130:
	mov	x1, #96
	sub	x0, x0, x1
	b	.L1124
.L1131:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1132:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1134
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
	b	.L1132
.L1134:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L1127
.L1135:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1136:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1140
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
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #88
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1137
.L1139:
	mov	x1, #-16
	add	x0, x0, x1
	b	.L1126
.L1140:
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
.L1141:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1143
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1141
.L1143:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L1136
.L1144:
	mov	x1, #72
	add	x0, x0, x1
.L1145:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1151
.L1146:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1150
.L1147:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1149
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1147
.L1149:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1145
.L1150:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1146
.L1151:
	mov	x1, #-72
	add	x0, x0, x1
.L1152:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1395
.L1153:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1394
.L1154:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1156
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1154
.L1156:
	mov	x1, #72
	add	x0, x0, x1
.L1157:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1165
	mov	x1, #40
	add	x0, x0, x1
.L1159:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1161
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
	b	.L1159
.L1161:
	mov	x0, x2
.L1162:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1164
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
	b	.L1162
.L1164:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1157
.L1165:
	mov	x1, #-72
	add	x0, x0, x1
.L1166:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1168
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1166
.L1168:
	mov	x1, #72
	add	x0, x0, x1
.L1169:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1177
	mov	x1, #48
	add	x0, x0, x1
.L1171:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1173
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
	b	.L1171
.L1173:
	mov	x0, x2
.L1174:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1176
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
	b	.L1174
.L1176:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1169
.L1177:
	mov	x1, #-72
	add	x0, x0, x1
.L1178:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1180
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1178
.L1180:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L1181:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1206
.L1182:
	ldr	x2, [x0]
	mov	x1, #72
	add	x1, x0, x1
	cmp	w2, #0
	beq	.L1184
	mov	x0, x1
	b	.L1182
.L1184:
	mov	x1, #1
	add	x1, x2, x1
	str	x1, [x0]
.L1185:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1205
.L1186:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1204
.L1187:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1203
.L1188:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1202
.L1189:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1201
.L1190:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1200
.L1191:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1199
.L1192:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1198
.L1193:
	mov	x1, #72
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1197
.L1194:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1196
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1194
.L1196:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L1181
.L1197:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #72
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1193
.L1198:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1192
.L1199:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1191
.L1200:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1190
.L1201:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1189
.L1202:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1188
.L1203:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1187
.L1204:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1186
.L1205:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1185
.L1206:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L1207:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1209
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L1207
.L1209:
	mov	x1, #-72
	add	x0, x0, x1
.L1210:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1212
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1210
.L1212:
	mov	x1, #72
	add	x0, x0, x1
.L1213:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1242
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L1215:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1217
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
	b	.L1215
.L1217:
	mov	x0, x2
.L1218:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1231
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
.L1220:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1228
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x0, x0, x1
.L1222:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1224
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
	b	.L1222
.L1224:
	mov	x0, x2
.L1225:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1227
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
	b	.L1225
.L1227:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L1220
.L1228:
	mov	x1, #-64
	add	x0, x0, x1
.L1229:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1218
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1229
.L1231:
	mov	x1, #72
	add	x0, x0, x1
.L1232:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1234
	mov	x1, #72
	add	x0, x0, x1
	b	.L1232
.L1234:
	mov	x1, #-72
	add	x0, x0, x1
.L1235:
	ldr	x1, [x0]
	mov	x2, #8
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L1239
.L1236:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1238
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1236
.L1238:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L1235
.L1239:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1241
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1239
.L1241:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #56
	add	x0, x0, x1
	b	.L1213
.L1242:
	mov	x1, #-72
	add	x0, x0, x1
.L1243:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1259
.L1244:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L1246
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L1244
.L1246:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L1247:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1255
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
.L1249:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1251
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
	b	.L1249
.L1251:
	mov	x0, x2
.L1252:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1254
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1252
.L1254:
	mov	x1, #32
	add	x0, x0, x1
	b	.L1247
.L1255:
	mov	x1, #-24
	add	x0, x0, x1
.L1256:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1258
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1256
.L1258:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1243
.L1259:
	mov	x1, #72
	add	x0, x0, x1
.L1260:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1262
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
	b	.L1260
.L1262:
	mov	x1, #-72
	add	x0, x0, x1
.L1263:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1265
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1263
.L1265:
	mov	x1, #72
	add	x0, x0, x1
.L1266:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1295
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L1268:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1270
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
	b	.L1268
.L1270:
	mov	x0, x2
.L1271:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1284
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
.L1273:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1281
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x0, x0, x1
.L1275:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1277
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
	b	.L1275
.L1277:
	mov	x0, x2
.L1278:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1280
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
	b	.L1278
.L1280:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x0, x0, x1
	b	.L1273
.L1281:
	mov	x1, #-64
	add	x0, x0, x1
.L1282:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1271
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1282
.L1284:
	mov	x1, #72
	add	x0, x0, x1
.L1285:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1287
	mov	x1, #72
	add	x0, x0, x1
	b	.L1285
.L1287:
	mov	x1, #-72
	add	x0, x0, x1
.L1288:
	ldr	x1, [x0]
	mov	x2, #16
	add	x0, x0, x2
	cmp	w1, #0
	beq	.L1292
.L1289:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1291
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1289
.L1291:
	mov	x1, #-88
	add	x0, x0, x1
	b	.L1288
.L1292:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1294
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1292
.L1294:
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
	b	.L1266
.L1295:
	mov	x1, #-72
	add	x0, x0, x1
.L1296:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1312
.L1297:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L1299
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L1297
.L1299:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x0, x0, x1
.L1300:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1308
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
.L1302:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1304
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
	b	.L1302
.L1304:
	mov	x0, x2
.L1305:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1307
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1305
.L1307:
	mov	x1, #32
	add	x0, x0, x1
	b	.L1300
.L1308:
	mov	x1, #-24
	add	x0, x0, x1
.L1309:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1311
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1309
.L1311:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1296
.L1312:
	mov	x1, #72
	add	x0, x0, x1
.L1313:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1318
	mov	x1, #32
	add	x0, x0, x1
.L1315:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1317
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-288
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1315
.L1317:
	mov	x1, #40
	add	x0, x0, x1
	b	.L1313
.L1318:
	mov	x1, #-72
	add	x0, x0, x1
.L1319:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1321
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1319
.L1321:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #15
	add	x1, x1, x2
	str	x1, [x0]
.L1322:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1329
.L1323:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1325
	mov	x1, #72
	add	x0, x0, x1
	b	.L1323
.L1325:
	mov	x1, #-72
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #144
	sub	x0, x0, x1
.L1326:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1328
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1326
.L1328:
	mov	x1, #72
	add	x0, x0, x1
	ldr	x1, [x0]
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	b	.L1322
.L1329:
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
.L1330:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1332
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1330
.L1332:
	mov	x1, #72
	add	x0, x0, x1
.L1333:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1383
	mov	x1, #24
	add	x0, x0, x1
.L1335:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1337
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
	b	.L1335
.L1337:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L1339:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #32
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1354
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #24
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L1341:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1343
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
	b	.L1341
.L1343:
	mov	x0, x2
.L1344:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1339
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
.L1346:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1353
.L1347:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1349
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1347
.L1349:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1350:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1352
	mov	x1, #72
	add	x0, x0, x1
	b	.L1350
.L1352:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1344
.L1353:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1346
.L1354:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1355:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1357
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
	b	.L1355
.L1357:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L1359:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1376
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
.L1361:
	ldr	x1, [x0]
	mov	x2, #-24
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1363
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
	b	.L1361
.L1363:
	mov	x0, x2
.L1364:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1359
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
.L1366:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1375
.L1367:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1369
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1367
.L1369:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1370:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1374
.L1371:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1373
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1371
.L1373:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1364
.L1374:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1370
.L1375:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1366
.L1376:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L1377:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1382
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L1379:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1381
	mov	x1, #72
	add	x0, x0, x1
	b	.L1379
.L1381:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L1377
.L1382:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1333
.L1383:
	mov	x1, #-72
	add	x0, x0, x1
.L1384:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1386
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1384
.L1386:
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #32
	add	x0, x0, x1
.L1387:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1389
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
	b	.L1387
.L1389:
	mov	x0, x2
.L1390:
	ldr	x1, [x0]
	mov	x2, #16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L308
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1392:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1390
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1392
.L1394:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1153
.L1395:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1152
.L1396:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L931
.L1397:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L930
.L1398:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1399:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1407
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #24
	add	x0, x0, x1
.L1401:
	ldr	x1, [x0]
	mov	x2, #-16
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1403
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
	b	.L1401
.L1403:
	mov	x0, x2
.L1404:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1406
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1404
.L1406:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1399
.L1407:
	mov	x1, #-64
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1408:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1430
	mov	x1, #8
	add	x0, x0, x1
.L1410:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #24
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1420
.L1411:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1416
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
.L1413:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1415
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
	b	.L1413
.L1415:
	mov	x1, #8
	add	x0, x0, x1
	b	.L1411
.L1416:
	mov	x1, #-8
	add	x0, x0, x1
.L1417:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1419
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1417
.L1419:
	mov	x1, #-96
	add	x0, x0, x1
	b	.L1408
.L1420:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #8
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1421:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1426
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
.L1423:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1425
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1423
.L1425:
	mov	x1, #8
	add	x0, x0, x1
	b	.L1421
.L1426:
	mov	x1, #-8
	add	x0, x0, x1
.L1427:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1429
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
	b	.L1427
.L1429:
	mov	x1, #-16
	add	x0, x0, x1
	b	.L1410
.L1430:
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L920
.L1431:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L816
.L1432:
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #24
	add	x3, x0, x3
	str	x2, [x3]
	b	.L705
.L1433:
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L704
.L1434:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x0]
	mov	x2, x0
	mov	x0, #32
	add	x0, x2, x0
	ldr	x0, [x0]
	mov	x3, #1
	add	x0, x0, x3
	mov	x3, #32
	add	x2, x2, x3
	str	x0, [x2]
	mov	x0, x1
.L1436:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1438
	mov	x1, #72
	add	x0, x0, x1
	b	.L1436
.L1438:
	mov	x1, #-72
	add	x0, x0, x1
.L1439:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L703
	mov	x1, #8
	add	x0, x0, x1
.L1441:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1450
.L1442:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1446
.L1443:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1445
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1443
.L1445:
	mov	x1, #96
	sub	x0, x0, x1
	b	.L1439
.L1446:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #32
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1447:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1449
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
	b	.L1447
.L1449:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L1442
.L1450:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #40
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1451:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	cmp	w2, #0
	bne	.L1455
.L1452:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1454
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
	b	.L1452
.L1454:
	mov	x1, #-16
	add	x0, x0, x1
	b	.L1441
.L1455:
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
.L1456:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1458
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #24
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1456
.L1458:
	mov	x1, #-8
	add	x0, x0, x1
	b	.L1451
.L1459:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L561
.L1460:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L331
.L1461:
	mov	x0, #-16
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #16
	add	x0, x2, x0
.L1462:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x19, x0, x2
	cmp	w1, #0
	beq	.L1464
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
	b	.L1462
.L1464:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
.L1465:
	ldr	x0, [x19]
	mov	x1, #32
	add	x20, x19, x1
	cmp	w0, #0
	beq	.L1467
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
	b	.L1465
.L1467:
	mov	x19, x20
.L1468:
	ldr	x0, [x19]
	cmp	w0, #0
	bne	.L1690
.L1469:
	mov	x1, #-24
	add	x1, x19, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1689
.L1470:
	mov	x1, #16
	sub	x1, x19, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1688
.L1471:
	mov	x1, #8
	sub	x1, x19, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1687
.L1472:
	cmp	w0, #0
	bne	.L1686
.L1473:
	mov	x0, #8
	add	x0, x19, x0
	ldr	x0, [x0]
	cmp	w0, #0
	bne	.L1685
.L1474:
	mov	x0, #16
	add	x0, x19, x0
	ldr	x0, [x0]
	cmp	w0, #0
	beq	.L1476
	mov	x1, #-1
	add	x0, x0, x1
	mov	x1, #16
	add	x1, x19, x1
	str	x0, [x1]
	b	.L1474
.L1476:
	mov	x0, #40
	add	x0, x19, x0
.L1477:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1491
.L1478:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1490
.L1479:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1489
.L1480:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1488
.L1481:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1487
.L1482:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	bne	.L1486
.L1483:
	mov	x1, #48
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1485
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #48
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1483
.L1485:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1477
.L1486:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1482
.L1487:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1481
.L1488:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1480
.L1489:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1479
.L1490:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1478
.L1491:
	mov	x1, #-72
	add	x0, x0, x1
.L1492:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1494
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1492
.L1494:
	mov	x1, #72
	add	x0, x0, x1
.L1495:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1499
.L1496:
	mov	x1, #40
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1498
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #40
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1496
.L1498:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1495
.L1499:
	mov	x1, #-72
	add	x0, x0, x1
.L1500:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1502
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1500
.L1502:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x0, [x2]
	mov	x1, #11
	add	x0, x0, x1
	str	x0, [x2]
.L1503:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L1508
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L1506:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1503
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
	b	.L1506
.L1508:
	mov	x0, #32
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #104
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #8
	sub	x0, x2, x0
.L1509:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1511
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1509
.L1511:
	mov	x1, #56
	add	x0, x0, x1
.L1512:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1514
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
	b	.L1512
.L1514:
	mov	x0, x2
.L1515:
	ldr	x1, [x0]
	mov	x2, #56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1536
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
.L1517:
	cmp	w1, #0
	beq	.L1519
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1517
.L1519:
	mov	x1, #72
	add	x0, x0, x1
.L1520:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1522
	mov	x1, #72
	add	x0, x0, x1
	b	.L1520
.L1522:
	mov	x1, #72
	sub	x0, x0, x1
.L1523:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1515
	mov	x1, #56
	add	x0, x0, x1
.L1525:
	ldr	x1, [x0]
	mov	x2, #-48
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1527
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
	b	.L1525
.L1527:
	mov	x0, x2
.L1528:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1535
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
.L1530:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1534
.L1531:
	mov	x1, #56
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1533
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1531
.L1533:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #56
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #80
	add	x0, x0, x1
	b	.L1528
.L1534:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1530
.L1535:
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1523
.L1536:
	mov	x0, x2
.L1537:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1539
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
	b	.L1537
.L1539:
	mov	x1, x2
.L1540:
	ldr	x0, [x1]
	mov	x2, #56
	add	x2, x1, x2
	cmp	w0, #0
	beq	.L1580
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
.L1542:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1550
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #40
	add	x0, x0, x1
.L1544:
	ldr	x1, [x0]
	mov	x2, #-32
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1546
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
	b	.L1544
.L1546:
	mov	x0, x2
.L1547:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1549
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1547
.L1549:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1542
.L1550:
	mov	x1, #-16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1551:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1556
	mov	x1, #40
	add	x0, x0, x1
.L1553:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1555
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1553
.L1555:
	mov	x1, #-112
	add	x0, x0, x1
	b	.L1551
.L1556:
	mov	x1, #72
	add	x0, x0, x1
.L1557:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1559
	mov	x1, #72
	add	x0, x0, x1
	b	.L1557
.L1559:
	mov	x1, #72
	sub	x1, x0, x1
.L1560:
	ldr	x2, [x1]
	mov	x0, #56
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1576
.L1561:
	mov	x3, #8
	add	x3, x1, x3
	ldr	x3, [x3]
	cmp	w3, #0
	beq	.L1563
	mov	x4, #-1
	add	x3, x3, x4
	mov	x4, #8
	add	x4, x1, x4
	str	x3, [x4]
	b	.L1561
.L1563:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
.L1564:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1572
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
.L1566:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1568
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
	b	.L1566
.L1568:
	mov	x0, x2
.L1569:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1571
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1569
.L1571:
	mov	x1, #56
	add	x0, x0, x1
	b	.L1564
.L1572:
	mov	x1, #-48
	add	x0, x0, x1
.L1573:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1575
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1573
.L1575:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x1, x0, x1
	b	.L1560
.L1576:
	mov	x0, #56
	add	x0, x1, x0
	ldr	x0, [x0]
	mov	x2, #-1
	add	x0, x0, x2
	mov	x2, #56
	add	x2, x1, x2
	str	x0, [x2]
.L1577:
	mov	x0, #24
	add	x0, x1, x0
	ldr	x0, [x0]
	cmp	w0, #0
	beq	.L1579
	mov	x2, #-1
	add	x0, x0, x2
	mov	x2, #24
	add	x2, x1, x2
	str	x0, [x2]
	b	.L1577
.L1579:
	mov	x2, #1
	add	x0, x0, x2
	mov	x2, #24
	add	x2, x1, x2
	str	x0, [x2]
	b	.L1540
.L1580:
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, x2
.L1582:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1584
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
	b	.L1582
.L1584:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L1586:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1684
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
.L1588:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1593
	mov	x1, #40
	add	x0, x0, x1
.L1590:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1592
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1590
.L1592:
	mov	x1, #32
	add	x0, x0, x1
	b	.L1588
.L1593:
	mov	x1, #-72
	add	x1, x0, x1
	mov	x0, x1
.L1595:
	ldr	x1, [x0]
	mov	x2, #8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1610
.L1596:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L1598
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L1596
.L1598:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x0, x0, x1
.L1599:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #48
	sub	x0, x1, x0
	cmp	w2, #0
	bne	.L1603
.L1600:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1602
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1600
.L1602:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1595
.L1603:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #-56
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1604:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1606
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
	b	.L1604
.L1606:
	mov	x0, x2
.L1607:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1609
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1607
.L1609:
	mov	x1, #56
	add	x0, x0, x1
	b	.L1599
.L1610:
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	ldr	x0, [x0]
	mov	x3, #5
	add	x0, x0, x3
	mov	x3, #8
	add	x1, x1, x3
	str	x0, [x1]
.L1612:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L1617
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L1615:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1612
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
	b	.L1615
.L1617:
	mov	x0, #32
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #8
	sub	x0, x2, x0
.L1618:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1620
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1618
.L1620:
	mov	x1, #72
	add	x0, x0, x1
.L1621:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1670
	mov	x1, #40
	add	x0, x0, x1
.L1623:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1625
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
	b	.L1623
.L1625:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L1627:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #56
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1642
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #40
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L1629:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1631
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1629
.L1631:
	mov	x1, #56
	sub	x0, x0, x1
.L1632:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1627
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
.L1634:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1641
.L1635:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1637
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1635
.L1637:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1638:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1640
	mov	x1, #72
	add	x0, x0, x1
	b	.L1638
.L1640:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1632
.L1641:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1634
.L1642:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1643:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1645
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1643
.L1645:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-56
	add	x0, x0, x1
.L1646:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1663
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
.L1648:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1650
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
	b	.L1648
.L1650:
	mov	x0, x2
.L1651:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1646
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
.L1653:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1662
.L1654:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1656
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1654
.L1656:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1657:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1661
.L1658:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1660
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1658
.L1660:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1651
.L1661:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1657
.L1662:
	mov	x1, #72
	sub	x0, x0, x1
	b	.L1653
.L1663:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L1664:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1669
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L1666:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1668
	mov	x1, #72
	add	x0, x0, x1
	b	.L1666
.L1668:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L1664
.L1669:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1621
.L1670:
	mov	x1, #72
	sub	x0, x0, x1
.L1671:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1683
.L1672:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1674
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1672
.L1674:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x0, [x2]
	mov	x1, #5
	add	x0, x0, x1
	str	x0, [x2]
.L1675:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L1680
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L1678:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1675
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
	b	.L1678
.L1680:
	mov	x0, #32
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #-1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #8
	sub	x0, x2, x0
.L1681:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1586
	mov	x1, #72
	sub	x0, x0, x1
	b	.L1681
.L1683:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1671
.L1684:
	mov	x1, #24
	add	x1, x0, x1
	b	.L63
.L1685:
	mov	x1, #-1
	add	x0, x0, x1
	mov	x1, #8
	add	x1, x19, x1
	str	x0, [x1]
	b	.L1473
.L1686:
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x19]
	b	.L1472
.L1687:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	sub	x2, x19, x2
	str	x1, [x2]
	b	.L1471
.L1688:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	sub	x2, x19, x2
	str	x1, [x2]
	b	.L1470
.L1689:
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #-24
	add	x2, x19, x2
	str	x1, [x2]
	b	.L1469
.L1690:
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x19]
	mov	x0, #-56
	add	x0, x19, x0
	ldr	x0, [x0]
	bl	putchar
	b	.L1468
.L1691:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #32
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1692:
	mov	x1, #16
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L307
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #16
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1692
.L1694:
	mov	x2, #-1
	add	x0, x0, x2
	str	x0, [x1]
	b	.L64
.L1695:
	mov	x0, #-32
	add	x0, x1, x0
	ldr	x0, [x0]
	bl	putchar
.L1696:
	ldr	x0, [x19]
	cmp	w0, #0
	beq	.L1700
.L1697:
	mov	x0, #48
	add	x0, x19, x0
	ldr	x0, [x0]
	cmp	w0, #0
	beq	.L1699
	mov	x1, #-1
	add	x0, x0, x1
	mov	x1, #48
	add	x1, x19, x1
	str	x0, [x1]
	b	.L1697
.L1699:
	mov	x0, #72
	add	x19, x19, x0
	b	.L1696
.L1700:
	mov	x0, #-72
	add	x0, x19, x0
.L1701:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1703
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1701
.L1703:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x0, [x2]
	mov	x1, #10
	add	x0, x0, x1
	str	x0, [x2]
.L1704:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L1709
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L1707:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1704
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
	b	.L1707
.L1709:
	mov	x0, #40
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #112
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #8
	sub	x0, x2, x0
.L1710:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1712
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1710
.L1712:
	mov	x1, #64
	add	x0, x0, x1
.L1713:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1715
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1713
.L1715:
	mov	x1, #-64
	add	x0, x0, x1
.L1716:
	ldr	x1, [x0]
	mov	x2, #64
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1737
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
.L1718:
	cmp	w1, #0
	beq	.L1720
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1718
.L1720:
	mov	x1, #72
	add	x0, x0, x1
.L1721:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1723
	mov	x1, #72
	add	x0, x0, x1
	b	.L1721
.L1723:
	mov	x1, #-72
	add	x0, x0, x1
.L1724:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1716
	mov	x1, #64
	add	x0, x0, x1
.L1726:
	ldr	x1, [x0]
	mov	x2, #-56
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1728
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
	b	.L1726
.L1728:
	mov	x0, x2
.L1729:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1736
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
.L1731:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1735
.L1732:
	mov	x1, #64
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1734
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1732
.L1734:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #64
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #80
	add	x0, x0, x1
	b	.L1729
.L1735:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1731
.L1736:
	mov	x1, #-80
	add	x0, x0, x1
	b	.L1724
.L1737:
	mov	x0, x2
.L1738:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1740
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	sub	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1738
.L1740:
	mov	x1, #-64
	add	x1, x0, x1
.L1741:
	ldr	x0, [x1]
	mov	x2, #64
	add	x2, x1, x2
	cmp	w0, #0
	beq	.L1781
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
.L1743:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1751
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #48
	add	x0, x0, x1
.L1745:
	ldr	x1, [x0]
	mov	x2, #-40
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1747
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
	b	.L1745
.L1747:
	mov	x0, x2
.L1748:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1750
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #40
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1748
.L1750:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1743
.L1751:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #72
	sub	x0, x0, x1
.L1752:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1757
	mov	x1, #48
	add	x0, x0, x1
.L1754:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1756
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1754
.L1756:
	mov	x1, #-120
	add	x0, x0, x1
	b	.L1752
.L1757:
	mov	x1, #72
	add	x0, x0, x1
.L1758:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1760
	mov	x1, #72
	add	x0, x0, x1
	b	.L1758
.L1760:
	mov	x1, #-72
	add	x1, x0, x1
.L1761:
	ldr	x2, [x1]
	mov	x0, #64
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1777
.L1762:
	mov	x3, #8
	add	x3, x1, x3
	ldr	x3, [x3]
	cmp	w3, #0
	beq	.L1764
	mov	x4, #-1
	add	x3, x3, x4
	mov	x4, #8
	add	x4, x1, x4
	str	x3, [x4]
	b	.L1762
.L1764:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
.L1765:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1773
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
.L1767:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1769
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
	b	.L1767
.L1769:
	mov	x0, x2
.L1770:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1772
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1770
.L1772:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1765
.L1773:
	mov	x1, #-56
	add	x0, x0, x1
.L1774:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1776
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1774
.L1776:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x1, x0, x1
	b	.L1761
.L1777:
	mov	x0, #64
	add	x0, x1, x0
	ldr	x0, [x0]
	mov	x2, #-1
	add	x0, x0, x2
	mov	x2, #64
	add	x2, x1, x2
	str	x0, [x2]
.L1778:
	mov	x0, #24
	add	x0, x1, x0
	ldr	x0, [x0]
	cmp	w0, #0
	beq	.L1780
	mov	x2, #-1
	add	x0, x0, x2
	mov	x2, #24
	add	x2, x1, x2
	str	x0, [x2]
	b	.L1778
.L1780:
	mov	x2, #1
	add	x0, x0, x2
	mov	x2, #24
	add	x2, x1, x2
	str	x0, [x2]
	b	.L1741
.L1781:
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, x2
.L1783:
	ldr	x1, [x0]
	mov	x2, #-64
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1785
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
	b	.L1783
.L1785:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L1787:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1886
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
.L1789:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1794
	mov	x1, #48
	add	x0, x0, x1
.L1791:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1793
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #16
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1791
.L1793:
	mov	x1, #24
	add	x0, x0, x1
	b	.L1789
.L1794:
	mov	x1, #-72
	add	x1, x0, x1
	mov	x0, x1
.L1796:
	ldr	x1, [x0]
	mov	x2, #8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1811
.L1797:
	mov	x2, #8
	add	x2, x0, x2
	ldr	x2, [x2]
	cmp	w2, #0
	beq	.L1799
	mov	x3, #-1
	add	x2, x2, x3
	mov	x3, #8
	add	x3, x0, x3
	str	x2, [x3]
	b	.L1797
.L1799:
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #64
	add	x0, x0, x1
.L1800:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #56
	sub	x0, x1, x0
	cmp	w2, #0
	bne	.L1804
.L1801:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1803
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #56
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1801
.L1803:
	mov	x1, #-8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	mov	x1, #80
	sub	x0, x0, x1
	b	.L1796
.L1804:
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #-64
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
.L1805:
	ldr	x1, [x0]
	mov	x2, #-8
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1807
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
	b	.L1805
.L1807:
	mov	x0, x2
.L1808:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1810
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1808
.L1810:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1800
.L1811:
	mov	x1, x0
	mov	x0, #8
	add	x0, x1, x0
	ldr	x0, [x0]
	mov	x3, #5
	add	x0, x0, x3
	mov	x3, #8
	add	x1, x1, x3
	str	x0, [x1]
.L1813:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L1818
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L1816:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1813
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
	b	.L1816
.L1818:
	mov	x0, #40
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #256
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #208
	add	x0, x2, x0
.L1819:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1821
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1819
.L1821:
	mov	x1, #72
	add	x0, x0, x1
.L1822:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1872
	mov	x1, #48
	add	x0, x0, x1
.L1824:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1826
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-48
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1824
.L1826:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #48
	sub	x1, x0, x1
	mov	x0, x1
.L1828:
	ldr	x2, [x0]
	mov	x1, x0
	mov	x0, #64
	add	x0, x1, x0
	cmp	w2, #0
	beq	.L1843
	mov	x3, #-1
	add	x2, x2, x3
	str	x2, [x1]
	mov	x2, #48
	add	x2, x1, x2
	ldr	x1, [x2]
	mov	x3, #-1
	add	x1, x1, x3
	str	x1, [x2]
.L1830:
	ldr	x1, [x0]
	mov	x2, #-64
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1832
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
	b	.L1830
.L1832:
	mov	x0, x2
.L1833:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1828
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
.L1835:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1842
.L1836:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1838
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1836
.L1838:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1839:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1841
	mov	x1, #72
	add	x0, x0, x1
	b	.L1839
.L1841:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x1, [x2]
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x2]
	b	.L1833
.L1842:
	mov	x1, #72
	sub	x0, x0, x1
	b	.L1835
.L1843:
	mov	x3, #1
	add	x2, x2, x3
	str	x2, [x1]
.L1844:
	ldr	x1, [x0]
	mov	x2, #-64
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1846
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
	b	.L1844
.L1846:
	mov	x3, #1
	add	x1, x1, x3
	str	x1, [x0]
	mov	x0, x2
.L1848:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1865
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
.L1850:
	ldr	x1, [x0]
	mov	x2, #-48
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1852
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
	b	.L1850
.L1852:
	mov	x0, x2
.L1853:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1848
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
.L1855:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1864
.L1856:
	mov	x1, #24
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1858
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1856
.L1858:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #24
	add	x2, x0, x2
	str	x1, [x2]
	mov	x1, #72
	add	x0, x0, x1
.L1859:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1863
.L1860:
	mov	x1, #8
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1862
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1860
.L1862:
	mov	x2, #1
	add	x1, x1, x2
	mov	x2, #8
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1853
.L1863:
	mov	x1, #72
	add	x0, x0, x1
	b	.L1859
.L1864:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1855
.L1865:
	mov	x2, #1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #8
	add	x0, x0, x1
.L1866:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1871
	mov	x2, #-1
	add	x1, x1, x2
	str	x1, [x0]
	mov	x1, #-8
	add	x0, x0, x1
.L1868:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1870
	mov	x1, #72
	add	x0, x0, x1
	b	.L1868
.L1870:
	mov	x1, #-64
	add	x0, x0, x1
	b	.L1866
.L1871:
	mov	x1, #64
	add	x0, x0, x1
	b	.L1822
.L1872:
	mov	x1, #-72
	add	x0, x0, x1
.L1873:
	ldr	x1, [x0]
	cmp	w1, #0
	bne	.L1885
.L1874:
	mov	x1, #32
	add	x1, x0, x1
	ldr	x1, [x1]
	cmp	w1, #0
	beq	.L1876
	mov	x2, #-1
	add	x1, x1, x2
	mov	x2, #32
	add	x2, x0, x2
	str	x1, [x2]
	b	.L1874
.L1876:
	mov	x1, #8
	add	x2, x0, x1
	ldr	x0, [x2]
	mov	x1, #4
	add	x1, x0, x1
	str	x1, [x2]
	mov	x1, #5
	add	x0, x0, x1
	str	x0, [x2]
.L1877:
	ldr	x0, [x2]
	cmp	w0, #0
	beq	.L1882
	mov	x1, #-1
	add	x0, x0, x1
	str	x0, [x2]
	mov	x0, x2
.L1880:
	ldr	x1, [x0]
	mov	x2, #72
	add	x2, x0, x2
	cmp	w1, #0
	beq	.L1877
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
	b	.L1880
.L1882:
	mov	x0, #40
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #-1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #256
	add	x1, x2, x0
	ldr	x0, [x1]
	mov	x3, #-1
	add	x0, x0, x3
	str	x0, [x1]
	mov	x0, #208
	add	x0, x2, x0
.L1883:
	ldr	x1, [x0]
	cmp	w1, #0
	beq	.L1787
	mov	x1, #72
	sub	x0, x0, x1
	b	.L1883
.L1885:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L1873
.L1886:
	mov	x1, #24
	add	x0, x0, x1
	b	.L37
.L1887:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L44
.L1888:
	mov	w0, #0
	ldr	x19, [x29, 4120]
	ldr	x20, [x29, 4112]
	ldp	x29, x30, [sp], 16
	mov	x16, #4112
	add	sp, sp, x16
	ret
.L1890:
	mov	x1, #-72
	add	x0, x0, x1
	b	.L17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
