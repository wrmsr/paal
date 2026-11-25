.text
.balign 16
.globl ifmv
ifmv:
	hint	#34
	mov	w3, w1
	mov	w1, w2
	mov	w2, w0
	add	w0, w3, w1
	sub	w1, w3, w1
	cmp	w2, #0
	csel	w0, w0, w1, ne
	ret
.type ifmv, @function
.size ifmv, .-ifmv
/* end function ifmv */

.text
.balign 16
.globl hoist1
hoist1:
	hint	#34
	movz	w3, #0
.L3:
	sub	w0, w0, #1
	add	w3, w3, #1
	cbnz	w0, .L3
	add	w0, w1, w2
	add	w0, w0, w3
	ret
.type hoist1, @function
.size hoist1, .-hoist1
/* end function hoist1 */

.text
.balign 16
.globl hoist2
hoist2:
	hint	#34
	add	w2, w1, w2
	movz	w1, #0
.L6:
	sub	w0, w0, #1
	add	w1, w1, w2
	cbnz	w0, .L6
	add	w0, w2, w1
	ret
.type hoist2, @function
.size hoist2, .-hoist2
/* end function hoist2 */

.section .note.GNU-stack,"",@progbits
