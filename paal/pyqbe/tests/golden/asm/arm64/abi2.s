.text
.balign 16
.globl sum
sum:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	str	x1, [x29, 24]
	str	x0, [x29, 16]
	ldr	s0, [x29, 16]
	ldr	s1, [x29, 24]
	fadd	s0, s0, s1
	ldp	x29, x30, [sp], 32
	ret
.type sum, @function
.size sum, .-sum
/* end function sum */

.section .note.GNU-stack,"",@progbits
