.text
.balign 4
_test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w0, #1
L2:
	cmp	w0, #0
	bne	L4
	mov	w0, #1
	b	L2
L4:
	ldp	x29, x30, [sp], 16
	ret
/* end function test */

