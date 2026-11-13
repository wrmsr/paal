.text
.balign 4
.globl _test
_test:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	mov	x1, #8
	add	x0, x29, #16
	add	x1, x0, x1
	mov	w0, #16
	sdiv	w17, w1, w0
	msub	w0, w17, w0, w1
	str	w0, [x1]
	adrp	x1, _a@page
	add	x1, x1, _a@pageoff
	str	w0, [x1]
	ldp	x29, x30, [sp], 32
	ret
/* end function test */

