.text
.balign 4
.globl _sum
_sum:
	hint	#34
	movz	w2, #0
L1:
	cmp	w1, #0
	ble	L3
	sub	w1, w1, #1
	sxtw	x3, w1
	ldr	w3, [x0, x3, lsl #2]
	add	w2, w2, w3
	b	L1
L3:
	mov	w0, w2
	ret
/* end function sum */

