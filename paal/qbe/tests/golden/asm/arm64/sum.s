.text
.balign 16
.globl sum
sum:
	hint	#34
	movz	w2, #0
.L1:
	cmp	w1, #0
	ble	.L3
	sub	w1, w1, #1
	sxtw	x3, w1
	lsl	x3, x3, #2
	add	x3, x0, x3
	ldr	w3, [x3]
	add	w2, w2, w3
	b	.L1
.L3:
	mov	w0, w2
	ret
.type sum, @function
.size sum, .-sum
/* end function sum */

.section .note.GNU-stack,"",@progbits
