.data
.balign 8
_arr:
	.byte 10
	.byte 196
	.byte 10
	.byte 100
	.byte 200
	.byte 0
/* end data */

.text
.balign 4
.globl _test
_test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	adrp	x1, _arr@page
	add	x1, x1, _arr@pageoff
	mov	w0, #-1
L2:
	mov	w2, w0
	ldrb	w0, [x1]
	cmp	w0, #0
	beq	L5
	mov	x3, #1
	add	x1, x1, x3
	cmp	w2, w0
	ble	L2
	mov	w0, w2
	b	L2
L5:
	adrp	x0, _a@page
	add	x0, x0, _a@pageoff
	str	w2, [x0]
	ldp	x29, x30, [sp], 16
	ret
/* end function test */

