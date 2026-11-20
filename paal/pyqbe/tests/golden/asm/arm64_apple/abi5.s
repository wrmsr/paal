.data
.balign 8
_fmt1:
	.ascii "t1: %s\n"
	.byte 0
/* end data */

.data
.balign 8
_fmt2:
	.ascii "t2: %d\n"
	.byte 0
/* end data */

.data
.balign 8
_fmt3:
	.ascii "t3: %f %d\n"
	.byte 0
/* end data */

.data
.balign 8
_fmt4:
	.ascii "t4: %d %f\n"
	.byte 0
/* end data */

.data
.balign 8
_fmt5:
	.ascii "t5: %f %lld\n"
	.byte 0
/* end data */

.data
.balign 8
_fmt6:
	.ascii "t6: %s\n"
	.byte 0
/* end data */

.data
.balign 8
_fmt7:
	.ascii "t7: %f %f\n"
	.byte 0
/* end data */

.data
.balign 8
_fmt8:
	.ascii "t8: %d %d %d %d\n"
	.byte 0
/* end data */

.data
.balign 8
_fmt9:
	.ascii "t9: %d %f\n"
	.byte 0
/* end data */

.data
.balign 8
_fmta:
	.ascii "ta: %d %f\n"
	.byte 0
/* end data */

.data
.balign 8
_fmtb:
	.ascii "tb: %d %d %f\n"
	.byte 0
/* end data */

.text
.balign 4
.globl _test
_test:
	hint	#34
	stp	x29, x30, [sp, -160]!
	mov	x29, sp
	add	x8, x29, #92
	bl	_t1
	sub	sp, sp, #16
	add	x1, sp, #0
	add	x0, x29, #92
	str	x0, [x1]
	adrp	x0, _fmt1@page
	add	x0, x0, _fmt1@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_t2
	add	x17, x29, #84
	str	x0, [x17]
	ldr	w0, [x29, 84]
	sub	sp, sp, #16
	add	x1, sp, #0
	str	w0, [x1]
	adrp	x0, _fmt2@page
	add	x0, x0, _fmt2@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_t3
	add	x17, x29, #76
	str	x0, [x17]
	ldr	s0, [x29, 76]
	ldr	w0, [x29, 80]
	fcvt	d0, s0
	sub	sp, sp, #16
	add	x1, sp, #8
	str	w0, [x1]
	add	x0, sp, #0
	str	d0, [x0]
	adrp	x0, _fmt3@page
	add	x0, x0, _fmt3@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_t4
	str	x1, [x29, 152]
	str	x0, [x29, 144]
	ldr	w0, [x29, 144]
	ldr	d0, [x29, 152]
	sub	sp, sp, #16
	add	x1, sp, #8
	str	d0, [x1]
	add	x1, sp, #0
	str	w0, [x1]
	adrp	x0, _fmt4@page
	add	x0, x0, _fmt4@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_t5
	str	x1, [x29, 136]
	str	x0, [x29, 128]
	ldr	s0, [x29, 128]
	fcvt	d0, s0
	ldr	x0, [x29, 136]
	sub	sp, sp, #16
	add	x1, sp, #8
	str	x0, [x1]
	add	x0, sp, #0
	str	d0, [x0]
	adrp	x0, _fmt5@page
	add	x0, x0, _fmt5@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_t6
	add	x17, x29, #68
	str	x1, [x17]
	add	x17, x29, #60
	str	x0, [x17]
	sub	sp, sp, #16
	add	x1, sp, #0
	add	x0, x29, #60
	str	x0, [x1]
	adrp	x0, _fmt6@page
	add	x0, x0, _fmt6@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_t7
	str	x1, [x29, 120]
	str	x0, [x29, 112]
	ldr	s0, [x29, 112]
	fcvt	d0, s0
	ldr	d1, [x29, 120]
	sub	sp, sp, #16
	add	x0, sp, #8
	str	d1, [x0]
	add	x0, sp, #0
	str	d0, [x0]
	adrp	x0, _fmt7@page
	add	x0, x0, _fmt7@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_t8
	add	x17, x29, #52
	str	x1, [x17]
	add	x17, x29, #44
	str	x0, [x17]
	ldr	w0, [x29, 44]
	ldr	w1, [x29, 48]
	ldr	w2, [x29, 52]
	ldr	w3, [x29, 56]
	sub	sp, sp, #32
	add	x4, sp, #24
	str	w3, [x4]
	add	x3, sp, #16
	str	w2, [x3]
	add	x2, sp, #8
	str	w1, [x2]
	add	x1, sp, #0
	str	w0, [x1]
	adrp	x0, _fmt8@page
	add	x0, x0, _fmt8@pageoff
	bl	_printf
	add	sp, sp, #32
	bl	_t9
	add	x17, x29, #36
	str	x0, [x17]
	ldr	w0, [x29, 36]
	ldr	s0, [x29, 40]
	fcvt	d0, s0
	sub	sp, sp, #16
	add	x1, sp, #8
	str	d0, [x1]
	add	x1, sp, #0
	str	w0, [x1]
	adrp	x0, _fmt9@page
	add	x0, x0, _fmt9@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_ta
	add	x17, x29, #28
	str	x0, [x17]
	ldrsb	w0, [x29, 28]
	ldr	s0, [x29, 32]
	fcvt	d0, s0
	sub	sp, sp, #16
	add	x1, sp, #8
	str	d0, [x1]
	add	x1, sp, #0
	str	w0, [x1]
	adrp	x0, _fmta@page
	add	x0, x0, _fmta@pageoff
	bl	_printf
	add	sp, sp, #16
	bl	_tb
	add	x17, x29, #20
	str	x0, [x17]
	add	x0, x29, #20
	add	x1, x0, #1
	ldrsb	w0, [x29, 20]
	ldrsb	w1, [x1]
	ldr	s0, [x29, 24]
	fcvt	d0, s0
	sub	sp, sp, #32
	add	x2, sp, #16
	str	d0, [x2]
	add	x2, sp, #8
	str	w1, [x2]
	add	x1, sp, #0
	str	w0, [x1]
	adrp	x0, _fmtb@page
	add	x0, x0, _fmtb@pageoff
	bl	_printf
	add	sp, sp, #32
	ldp	x29, x30, [sp], 160
	ret
/* end function test */

