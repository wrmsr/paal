.text
.balign 4
.globl _test
_test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	cmp	w0, #0
	bne	L2
	mov	w0, #0
	b	L3
L2:
	mov	w0, #1
L3:
	ldp	x29, x30, [sp], 16
	ret
/* end function test */

