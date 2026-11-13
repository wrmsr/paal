.text
.balign 16
.globl ifmv
ifmv:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	cmp	w0, #0
	bne	.L2
	sub	w0, w1, w2
	b	.L3
.L2:
	add	w0, w1, w2
.L3:
	ldp	x29, x30, [sp], 16
	ret
.type ifmv, @function
.size ifmv, .-ifmv
/* end function ifmv */

.text
.balign 16
.globl hoist1
hoist1:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w3, #0
.L6:
	mov	w4, #1
	sub	w0, w0, w4
	mov	w4, #1
	add	w3, w3, w4
	cmp	w0, #0
	bne	.L6
	add	w0, w1, w2
	add	w0, w0, w3
	ldp	x29, x30, [sp], 16
	ret
.type hoist1, @function
.size hoist1, .-hoist1
/* end function hoist1 */

.text
.balign 16
.globl hoist2
hoist2:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	add	w2, w1, w2
	mov	w1, #0
.L11:
	mov	w3, #1
	sub	w0, w0, w3
	add	w1, w1, w2
	cmp	w0, #0
	bne	.L11
	add	w0, w2, w1
	ldp	x29, x30, [sp], 16
	ret
.type hoist2, @function
.size hoist2, .-hoist2
/* end function hoist2 */

.section .note.GNU-stack,"",@progbits
