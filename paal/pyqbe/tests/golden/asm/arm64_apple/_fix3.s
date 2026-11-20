.text
.balign 4
_test:
	hint	#34
	movz	w1, #100
	movz	w0, #0
L1:
	cmp	w1, #10
	ble	L3
	sub	w0, w0, w1
	b	L4
L3:
	add	w0, w0, w1
	sub	w1, w1, #1
L4:
	sub	w1, w1, #1
	cbnz	w1, L1
	ret
/* end function test */

