.text
.balign 4
_dragon:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
L1:
	b	L1
/* end function dragon */

