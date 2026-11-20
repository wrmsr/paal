.text
.balign 16
.globl ifmv
ifmv:
	hint	#34
	cbnz	w0, .L2
	sub	w0, w1, w2
	b	.L3
.L2:
	add	w0, w1, w2
.L3:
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
.L5:
	sub	w0, w0, #1
	add	w3, w3, #1
	cbnz	w0, .L5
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
.L8:
	sub	w0, w0, #1
	add	w1, w1, w2
	cbnz	w0, .L8
	add	w0, w2, w1
	ret
.type hoist2, @function
.size hoist2, .-hoist2
/* end function hoist2 */

.section .note.GNU-stack,"",@progbits
