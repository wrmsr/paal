.text
.balign 16
dragon:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
.L1:
	b	.L1
.type dragon, @function
.size dragon, .-dragon
/* end function dragon */

.section .note.GNU-stack,"",@progbits
