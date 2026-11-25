.text
.balign 16
.globl f
f:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	mov	w2, w0
	str	wzr, [x29, 24]
	add	x1, x29, #28
	add	x0, x29, #24
	cmp	w2, #0
	csel	x1, x0, x1, ne
	mov	w0, #1
	str	w0, [x1]
	ldr	w0, [x29, 24]
	ldp	x29, x30, [sp], 32
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
