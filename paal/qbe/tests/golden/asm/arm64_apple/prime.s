.text
.balign 4
.globl _test
_test:
	hint	#34
	movz	w3, #13
	movz	w2, #5
L1:
	mov	w1, w3
	add	w3, w1, #2
	mov	w0, #3
L2:
	sdiv	w17, w1, w0
	msub	w4, w17, w0, w1
	cbz	w4, L1
	add	w0, w0, #2
	mul	w4, w0, w0
	cmp	w4, w1
	ble	L2
	add	w2, w2, #1
	movz	w0, #10001
	cmp	w2, w0
	bne	L1
	adrp	x0, _a@page
	add	x0, x0, _a@pageoff
	str	w1, [x0]
	ret
/* end function test */

