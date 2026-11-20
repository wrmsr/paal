.text
.balign 4
_test:
	hint	#34
	mov	w0, #1
L1:
	cbnz	w0, L3
	mov	w0, #1
	b	L1
L3:
	ret
/* end function test */

