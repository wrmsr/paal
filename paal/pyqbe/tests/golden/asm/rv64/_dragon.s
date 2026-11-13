.text
.balign 16
dragon:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
.L1:
	j .L1
.type dragon, @function
.size dragon, .-dragon
/* end function dragon */

.section .note.GNU-stack,"",@progbits
