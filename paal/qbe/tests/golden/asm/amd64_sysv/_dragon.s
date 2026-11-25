.text
.balign 16
dragon:
	endbr64
.p2align 4
.Lbb1:
	jmp .Lbb1
.type dragon, @function
.size dragon, .-dragon
/* end function dragon */

.section .note.GNU-stack,"",@progbits
