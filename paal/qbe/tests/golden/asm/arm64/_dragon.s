.text
.balign 16
dragon:
	hint	#34
.L1:
	b	.L1
.type dragon, @function
.size dragon, .-dragon
/* end function dragon */

.section .note.GNU-stack,"",@progbits
